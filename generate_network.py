#!/usr/bin/env python3

import argparse
import os
import asyncio
from collections import defaultdict
import math
import random

import networkx as nx
from pyvis.network import Network
from PIL import Image

try:
    from pyppeteer import launch
except Exception:
    launch = None


def parse_sif(sif_path):
    edges = []
    nodes = set()
    with open(sif_path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split('\t')
            # expect format: source \t relation \t target
            if len(parts) >= 3:
                src = parts[0].strip()
                tgt = parts[2].strip()
                if src and tgt:
                    edges.append((src, tgt))
                    nodes.add(src)
                    nodes.add(tgt)
            else:
                # try splitting by whitespace as fallback
                parts = line.split()
                if len(parts) >= 3:
                    src = parts[0].strip()
                    tgt = parts[2].strip()
                    edges.append((src, tgt))
                    nodes.add(src)
                    nodes.add(tgt)
    return list(nodes), edges


def degree_color(deg, min_deg, max_deg):
    # interpolate between two colors (blue -> orange)
    # colors in RGB
    c1 = (66, 133, 244)   # blue
    c2 = (255, 167, 38)   # orange
    if max_deg == min_deg:
        t = 0.0
    else:
        t = float(deg - min_deg) / float(max_deg - min_deg)
    r = int(c1[0] + (c2[0] - c1[0]) * t)
    g = int(c1[1] + (c2[1] - c1[1]) * t)
    b = int(c1[2] + (c2[2] - c1[2]) * t)
    return '#%02x%02x%02x' % (r, g, b)


def extract_palette_from_image(image_path, num_colors=6):
    """Extract a small palette (hex colors) from an image using PIL adaptive quantization."""
    try:
        im = Image.open(image_path).convert('RGBA')
    except Exception:
        return None
    # downsize for speed
    im = im.resize((200, 200))
    pal = im.convert('P', palette=Image.ADAPTIVE, colors=num_colors)
    palette = pal.getpalette()  # flat list
    color_counts = pal.getcolors(200 * 200)
    if not color_counts:
        return None
    # sort by count desc
    color_counts.sort(reverse=True)
    colors = []
    for count, idx in color_counts:
        r = palette[idx * 3]
        g = palette[idx * 3 + 1]
        b = palette[idx * 3 + 2]
        colors.append('#%02x%02x%02x' % (r, g, b))
        if len(colors) >= num_colors:
            break
    return colors


def place_neighbors_in_circles(G, degs, base_positions=None, top_hubs=None, radius_base=140, gap=14):
    """
    Compute positions where for each hub in top_hubs (list of nodes), its small-degree neighbors
    are arranged in one or more concentric circles around the hub. Returns a dict node->(x,y).
    - base_positions: optional dict of initial positions (spring layout)
    - radius_base: starting radius for the first ring
    - gap: minimal gap between nodes (in coordinate units)
    """
    # start with base positions (spring layout) if not provided
    if base_positions is None:
        base_positions = nx.spring_layout(G, seed=42, k=None)

    positions = {n: (float(x), float(y)) for n, (x, y) in base_positions.items()}

    assigned = set()

    # hubs: if not provided, choose top degree nodes (top 5% or min 3)
    if top_hubs is None:
        deg_sorted = sorted(degs.items(), key=lambda kv: kv[1], reverse=True)
        k = max(3, int(len(deg_sorted) * 0.05))
        top_hubs = [n for n, d in deg_sorted[:k]]

    # helper to check overlap
    def is_overlapping(x, y, min_dist=20):
        for other, (ox, oy) in positions.items():
            if other == None:
                continue
            dx = ox - x
            dy = oy - y
            if dx * dx + dy * dy < (min_dist * min_dist):
                return True
        return False

    for hub in top_hubs:
        if hub not in G:
            continue
        hub_x, hub_y = positions.get(hub, (random.random() * 100, random.random() * 100))
        nbrs = [n for n in G.neighbors(hub) if n != hub]
        if not nbrs:
            continue
        # treat other hubs differently: keep them at base positions
        outer_nbrs = [n for n in nbrs if n not in top_hubs]
        if not outer_nbrs:
            continue

        m = len(outer_nbrs)
        # decide number per ring: try to pack into rings of size up to 'per_ring'
        per_ring = int(math.ceil(8 * math.sqrt(m)))  # heuristic
        angle_step = 2 * math.pi / max(per_ring, m)
        ring = 0
        placed = 0
        current_index = 0
        # iterate rings until all placed
        while placed < m:
            ring_capacity = per_ring * (1 + ring)
            # radius grows with ring count
            radius = radius_base + ring * (gap * 6)
            # compute angles for this ring
            items_this_ring = min(m - placed, ring_capacity)
            for i in range(items_this_ring):
                idx = outer_nbrs[current_index]
                theta = (i / float(items_this_ring)) * 2 * math.pi
                x = hub_x + math.cos(theta) * radius
                y = hub_y + math.sin(theta) * radius
                # if overlapping with any assigned position, push outward
                attempts = 0
                while is_overlapping(x, y, min_dist=gap + 6) and attempts < 6:
                    radius += gap * 1.5
                    x = hub_x + math.cos(theta) * radius
                    y = hub_y + math.sin(theta) * radius
                    attempts += 1
                positions[idx] = (x, y)
                assigned.add(idx)
                current_index += 1
                placed += 1
                if current_index >= m:
                    break
            ring += 1

    return positions


async def render_html_to_png(html_path, png_path, width=1400, height=1000):
    # try to support specifying an existing Chrome/Chromium on Windows via CHROME_PATH
    if launch is None:
        raise RuntimeError('pyppeteer not available; please install pyppeteer (pip install pyppeteer)')

    launch_kwargs = {'args': ['--disable-setuid-sandbox', '--disable-dev-shm-usage']}
    # if user set CHROME_PATH environment variable, use it to avoid a large Chromium download
    chrome_path = os.environ.get('CHROME_PATH') or os.environ.get('CHROMIUM_PATH')
    if chrome_path:
        launch_kwargs['executablePath'] = chrome_path
        # on Windows, pass headless True explicitly
        launch_kwargs['headless'] = True

    browser = await launch(**launch_kwargs)
    page = await browser.newPage()
    await page.setViewport({'width': width, 'height': height})
    abs_html = os.path.abspath(html_path)
    await page.goto('file://' + abs_html)
    # give VisJS time to stabilize layout
    await asyncio.sleep(3)
    await page.screenshot({'path': png_path, 'fullPage': True})
    await browser.close()


def build_and_export(sif_path, out_html, out_png, width=1400, height=1000, render_png=True, palette_image=None, hub_count=None):
    nodes, edges = parse_sif(sif_path)
    G = nx.Graph()
    G.add_nodes_from(nodes)
    G.add_edges_from(edges)

    degs = dict(G.degree())
    if degs:
        min_deg = min(degs.values())
        max_deg = max(degs.values())
    else:
        min_deg = max_deg = 0

    # try to extract palette from provided image
    palette = None
    if palette_image and os.path.exists(palette_image):
        palette = extract_palette_from_image(palette_image, num_colors=6)
    if not palette:
        # fallback palette
        palette = ['#42a1f4', '#ffb322', '#fafafa', '#9aa6b2', '#ff7043', '#7bd389']

    # create a dark, high-contrast network similar to the pyvis example
    net = Network(height=f'{height}px', width=f'{width}px', bgcolor='#0d0d0d', font_color='#e6e6e6')
    net.barnes_hut()

    # compute base layout and then place neighbors in circles for hubs
    base_pos = nx.spring_layout(G, seed=42)
    # choose top hubs by degree if hub_count set
    top_hubs = None
    if hub_count is not None and hub_count > 0:
        top_hubs = [n for n, _ in sorted(degs.items(), key=lambda kv: kv[1], reverse=True)[:hub_count]]

    positions = place_neighbors_in_circles(G, degs, base_positions=base_pos, top_hubs=top_hubs)

    # add nodes with visual properties and fixed positions to avoid overlap
    for n in G.nodes():
        d = degs.get(n, 0)
        # map degree to palette index
        if max_deg == min_deg:
            pi = 0
        else:
            t = float(d - min_deg) / float(max_deg - min_deg)
            pi = int(t * (len(palette) - 1))
        color = palette[pi]
        size = 10 + (d * 2)
        x, y = positions.get(n, (random.random() * 800 - 400, random.random() * 800 - 400))
        # pyvis supports fixed position via 'fixed' argument; set physics False for these nodes
        net.add_node(n, label=n, title=f"{n} (degree={d})", color=color, size=size, x=int(x), y=int(y), fixed=True)

    # add edges
    for u, v in G.edges():
        net.add_edge(u, v, color='#9aa6b2', width=1)

    # VisJS options: dark, subtle glows, smooth edges and refined physics
    options = """
var options = {
  "nodes": {
    "borderWidth": 2,
    "borderWidthSelected": 4,
    "shadow": true,
    "font": {"color":"#ffffff", "size":14, "face":"Tahoma"}
  },
  "edges": {
    "color": {"color":"#9aa6b2", "highlight":"#ffffff"},
    "smooth": {"enabled": true, "type": "dynamic"},
    "shadow": true
  },
  "physics": {
    "enabled": false
  },
  "interaction": {
    "hover": true,
    "tooltipDelay": 200,
    "dragNodes": true,
    "zoomView": true,
    "multiselect": false
  }
}
"""
    net.set_options(options)

    # write HTML
    net.write_html(out_html)

    # render to PNG using headless browser if requested
    if render_png:
        try:
            asyncio.get_event_loop().run_until_complete(render_html_to_png(out_html, out_png, width=width, height=height))
        except Exception as e:
            print('Failed to render PNG with pyppeteer:', e)
            print('HTML saved to', out_html)
            return

        print('Network PNG written to', out_png)
    else:
        print('HTML saved to', out_html)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Generate attractive network PNG from a .sif file using pyvis')
    parser.add_argument('--sif', default='subnetwork1.sif', help='Path to .sif file')
    parser.add_argument('--out-html', default='subnetwork1_net.html', help='Output HTML file')
    parser.add_argument('--out-png', default='subnetwork1_net.png', help='Output PNG file')
    parser.add_argument('--width', type=int, default=1400, help='Output image width in pixels')
    parser.add_argument('--height', type=int, default=1000, help='Output image height in pixels')
    parser.add_argument('--no-render', action='store_true', help='Do not attempt to render PNG (only write HTML)')
    parser.add_argument('--palette-image', default='subnetworkw1_net.png', help='Image to extract color palette from')
    parser.add_argument('--hub-count', type=int, default=5, help='Number of top-degree hub nodes to arrange neighbors around')
    args = parser.parse_args()

    sif_path = args.sif
    out_html = args.out_html
    out_png = args.out_png

    # if relative path given, assume in same folder as this script
    if not os.path.isabs(sif_path):
        sif_path = os.path.join(os.path.dirname(__file__), sif_path)
    if not os.path.isabs(out_html):
        out_html = os.path.join(os.path.dirname(__file__), out_html)
    if not os.path.isabs(out_png):
        out_png = os.path.join(os.path.dirname(__file__), out_png)

    palette_image = args.palette_image
    if not os.path.isabs(palette_image):
        palette_image = os.path.join(os.path.dirname(__file__), palette_image)

    build_and_export(sif_path, out_html, out_png, width=args.width, height=args.height, render_png=(not args.no_render), palette_image=palette_image, hub_count=args.hub_count)