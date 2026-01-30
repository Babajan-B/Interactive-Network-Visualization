#!/usr/bin/env python3
"""
Flask Web Application for Interactive Network Visualization
Upload SIF files and generate beautiful network visualizations with various templates
"""

import os
import uuid
import shutil
import asyncio
from flask import Flask, render_template, request, jsonify, send_file, redirect, url_for
from werkzeug.utils import secure_filename
import networkx as nx
from pyvis.network import Network
from PIL import Image
import math
import random
import json
import base64
from io import BytesIO
import subprocess
import tempfile
from datetime import datetime

# Add imports for image generation
try:
    from pyppeteer import launch
except Exception:
    launch = None

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['OUTPUT_FOLDER'] = 'static/outputs'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Ensure directories exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['OUTPUT_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'sif', 'txt'}

# Node shapes available in vis.js
NODE_SHAPES = {
    'dot': 'Circle',
    'circle': 'Circle (Border)',
    'ellipse': 'Ellipse',
    'box': 'Rectangle',
    'square': 'Square',
    'diamond': 'Diamond',
    'triangle': 'Triangle',
    'triangleDown': 'Triangle Down',
    'star': 'Star',
    'hexagon': 'Hexagon'
}

# Edge types
EDGE_TYPES = {
    'dynamic': 'Dynamic Smooth',
    'continuous': 'Continuous Smooth',
    'discrete': 'Discrete Smooth',
    'diagonalCross': 'Diagonal Cross',
    'straightCross': 'Straight Cross',
    'horizontal': 'Horizontal',
    'vertical': 'Vertical',
    'curvedCW': 'Curved Clockwise',
    'curvedCCW': 'Curved Counter-Clockwise',
    'cubicBezier': 'Cubic Bezier'
}

# Enhanced network templates with more options
NETWORK_TEMPLATES = {
    'dark_modern': {
        'name': 'Dark Modern',
        'bgcolor': '#0d1117',
        'font_color': '#f0f6fc',
        'edge_color': '#30363d',
        'highlight_color': '#58a6ff',
        'physics': True,
        'description': 'Modern dark theme with blue highlights'
    },
    'light_clean': {
        'name': 'Light Clean',
        'bgcolor': '#ffffff',
        'font_color': '#24292f',
        'edge_color': '#d0d7de',
        'highlight_color': '#0969da',
        'physics': True,
        'description': 'Clean light theme with sharp contrasts'
    },
    'scientific_light': {
        'name': 'Scientific Light',
        'bgcolor': '#fafbfc',
        'font_color': '#2c3e50',
        'edge_color': '#bdc3c7',
        'highlight_color': '#3498db',
        'physics': True,
        'description': 'Publication-ready light theme'
    },
    'vibrant_dark': {
        'name': 'Vibrant Dark',
        'bgcolor': '#1a1a2e',
        'font_color': '#ffffff',
        'edge_color': '#16213e',
        'highlight_color': '#ff6b6b',
        'physics': True,
        'description': 'Colorful nodes with dark background'
    },
    'minimal_light': {
        'name': 'Minimal Light',
        'bgcolor': '#f8f9fa',
        'font_color': '#495057',
        'edge_color': '#dee2e6',
        'highlight_color': '#007bff',
        'physics': False,
        'description': 'Minimal light design with fixed positions'
    },
    'ocean_blue': {
        'name': 'Ocean Blue',
        'bgcolor': '#0c4a6e',
        'font_color': '#e0f2fe',
        'edge_color': '#0284c7',
        'highlight_color': '#38bdf8',
        'physics': True,
        'description': 'Ocean-inspired blue theme'
    },
    'forest_green': {
        'name': 'Forest Green',
        'bgcolor': '#064e3b',
        'font_color': '#ecfdf5',
        'edge_color': '#059669',
        'highlight_color': '#34d399',
        'physics': True,
        'description': 'Nature-inspired green theme'
    },
    'sunset_orange': {
        'name': 'Sunset Orange',
        'bgcolor': '#7c2d12',
        'font_color': '#fef7ed',
        'edge_color': '#ea580c',
        'highlight_color': '#fb923c',
        'physics': True,
        'description': 'Warm sunset colors'
    }
}

# Color palettes for different themes
COLOR_PALETTES = {
    'dark_modern': ['#58a6ff', '#7ee787', '#ffa657', '#f85149', '#a5a5f6', '#ff9bce'],
    'light_clean': ['#0969da', '#1a7f37', '#bf8700', '#d1242f', '#8250df', '#bf4b8a'],
    'scientific_light': ['#2c3e50', '#3498db', '#e74c3c', '#2ecc71', '#f39c12', '#9b59b6'],
    'vibrant_dark': ['#ff6b6b', '#4ecdc4', '#45b7d1', '#96ceb4', '#ffeaa7', '#dda0dd'],
    'minimal_light': ['#495057', '#6c757d', '#adb5bd', '#ced4da', '#dee2e6', '#f8f9fa'],
    'ocean_blue': ['#0ea5e9', '#06b6d4', '#14b8a6', '#10b981', '#84cc16', '#eab308'],
    'forest_green': ['#059669', '#0d9488', '#65a30d', '#ca8a04', '#dc2626', '#7c3aed'],
    'sunset_orange': ['#ea580c', '#dc2626', '#7c2d12', '#a16207', '#9333ea', '#c2410c']
}


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def parse_sif(sif_path):
    """Parse SIF file and return nodes and edges"""
    edges = []
    nodes = set()
    
    with open(sif_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
                
            parts = line.split('\t')
            if len(parts) >= 3:
                src = parts[0].strip()
                tgt = parts[2].strip()
                if src and tgt:
                    edges.append((src, tgt))
                    nodes.add(src)
                    nodes.add(tgt)
            else:
                # Fallback: split by whitespace
                parts = line.split()
                if len(parts) >= 3:
                    src = parts[0].strip()
                    tgt = parts[2].strip()
                    edges.append((src, tgt))
                    nodes.add(src)
                    nodes.add(tgt)
    
    return list(nodes), edges


def extract_palette_from_image(image_path, num_colors=6):
    """Extract color palette from an image"""
    try:
        im = Image.open(image_path).convert('RGBA')
        im = im.resize((200, 200))
        pal = im.convert('P', palette=Image.ADAPTIVE, colors=num_colors)
        palette = pal.getpalette()
        color_counts = pal.getcolors(200 * 200)
        
        if not color_counts:
            return None
            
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
    except Exception as e:
        print(f"Error extracting palette: {e}")
        return None


def improved_force_directed_layout(G, iterations=200, k_factor=3.0, avoid_overlap=True):
    """
    Improved force-directed layout with better overlap avoidance
    """
    import numpy as np
    
    # Get number of nodes
    n = len(G.nodes())
    if n == 0:
        return {}
    
    # Calculate optimal k value based on network size
    k = k_factor * math.sqrt(1.0 / n)
    
    # Initialize positions randomly
    pos = {}
    nodes = list(G.nodes())
    
    # Use circular initial placement for better distribution
    if n <= 50:
        # Small networks: use circular placement
        for i, node in enumerate(nodes):
            angle = 2 * math.pi * i / n
            radius = max(200, n * 15)
            pos[node] = (radius * math.cos(angle), radius * math.sin(angle))
    else:
        # Large networks: use grid-based initial placement
        grid_size = int(math.ceil(math.sqrt(n)))
        spacing = max(100, n * 2)
        for i, node in enumerate(nodes):
            row = i // grid_size
            col = i % grid_size
            # Add some randomization to avoid perfect grid
            x = (col - grid_size/2) * spacing + random.uniform(-spacing*0.2, spacing*0.2)
            y = (row - grid_size/2) * spacing + random.uniform(-spacing*0.2, spacing*0.2)
            pos[node] = (x, y)
    
    # Force-directed algorithm with overlap avoidance
    for iteration in range(iterations):
        # Calculate forces
        forces = {node: [0.0, 0.0] for node in nodes}
        
        # Repulsive forces between all pairs of nodes
        for i, node1 in enumerate(nodes):
            for j, node2 in enumerate(nodes[i+1:], i+1):
                x1, y1 = pos[node1]
                x2, y2 = pos[node2]
                dx = x2 - x1
                dy = y2 - y1
                distance = math.sqrt(dx*dx + dy*dy)
                
                if distance > 0:
                    # Stronger repulsion for very close nodes (overlap avoidance)
                    if avoid_overlap and distance < 50:
                        repulsion = k * k / (distance * distance) * 3.0
                    else:
                        repulsion = k * k / (distance * distance)
                    
                    # Normalize direction
                    dx_norm = dx / distance
                    dy_norm = dy / distance
                    
                    # Apply forces
                    forces[node1][0] -= repulsion * dx_norm
                    forces[node1][1] -= repulsion * dy_norm
                    forces[node2][0] += repulsion * dx_norm
                    forces[node2][1] += repulsion * dy_norm
        
        # Attractive forces for connected nodes
        for edge in G.edges():
            node1, node2 = edge
            x1, y1 = pos[node1]
            x2, y2 = pos[node2]
            dx = x2 - x1
            dy = y2 - y1
            distance = math.sqrt(dx*dx + dy*dy)
            
            if distance > 0:
                attraction = distance * distance / k
                
                # Normalize direction
                dx_norm = dx / distance
                dy_norm = dy / distance
                
                # Apply forces
                forces[node1][0] += attraction * dx_norm * 0.5
                forces[node1][1] += attraction * dy_norm * 0.5
                forces[node2][0] -= attraction * dx_norm * 0.5
                forces[node2][1] -= attraction * dy_norm * 0.5
        
        # Update positions with temperature cooling
        temperature = max(0.01, 1.0 - iteration / iterations)
        
        for node in nodes:
            force_magnitude = math.sqrt(forces[node][0]**2 + forces[node][1]**2)
            if force_magnitude > 0:
                # Limit displacement by temperature
                displacement = min(force_magnitude * temperature, 50 * temperature)
                
                # Normalize force direction
                fx_norm = forces[node][0] / force_magnitude
                fy_norm = forces[node][1] / force_magnitude
                
                # Update position
                pos[node] = (
                    pos[node][0] + displacement * fx_norm,
                    pos[node][1] + displacement * fy_norm
                )
    
    # Scale positions to reasonable range
    if pos:
        x_coords = [p[0] for p in pos.values()]
        y_coords = [p[1] for p in pos.values()]
        x_min, x_max = min(x_coords), max(x_coords)
        y_min, y_max = min(y_coords), max(y_coords)
        
        # Scale to fit in 2000x2000 area with margins
        scale_x = 1800 / max(1, x_max - x_min)
        scale_y = 1800 / max(1, y_max - y_min)
        scale = min(scale_x, scale_y)
        
        # Center and scale
        center_x = (x_min + x_max) / 2
        center_y = (y_min + y_max) / 2
        
        for node in pos:
            x, y = pos[node]
            pos[node] = (
                (x - center_x) * scale,
                (y - center_y) * scale
            )
    
    return pos


async def render_html_to_png(html_path, png_path, width=1400, height=1000):
    """Render HTML to high-resolution PNG using pyppeteer"""
    if launch is None:
        raise RuntimeError('pyppeteer not available; please install pyppeteer (pip install pyppeteer)')

    launch_kwargs = {'args': ['--disable-setuid-sandbox', '--disable-dev-shm-usage']}
    chrome_path = os.environ.get('CHROME_PATH') or os.environ.get('CHROMIUM_PATH')
    if chrome_path:
        launch_kwargs['executablePath'] = chrome_path
        launch_kwargs['headless'] = True

    browser = await launch(**launch_kwargs)
    page = await browser.newPage()
    await page.setViewport({'width': width, 'height': height})
    abs_html = os.path.abspath(html_path)
    await page.goto('file://' + abs_html)
    await asyncio.sleep(3)  # Wait for network to stabilize
    await page.screenshot({'path': png_path, 'fullPage': True})
    await browser.close()


def place_neighbors_in_circles(G, degs, base_positions=None, top_hubs=None, radius_base=140, gap=14):
    """Place neighbor nodes in circular arrangements around hub nodes"""
    if base_positions is None:
        base_positions = nx.spring_layout(G, seed=42, k=None)

    positions = {n: (float(x) * 1000, float(y) * 1000) for n, (x, y) in base_positions.items()}

    if top_hubs is None:
        deg_sorted = sorted(degs.items(), key=lambda kv: kv[1], reverse=True)
        k = max(3, int(len(deg_sorted) * 0.05))
        top_hubs = [n for n, d in deg_sorted[:k]]

    def is_overlapping(x, y, min_dist=20):
        for other, (ox, oy) in positions.items():
            if other is None:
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
        nbrs = [n for n in G.neighbors(hub) if n != hub and n not in top_hubs]
        
        if not nbrs:
            continue

        m = len(nbrs)
        per_ring = max(6, int(math.ceil(2 * math.pi * radius_base / 60)))
        
        ring = 0
        placed = 0
        
        while placed < m:
            radius = radius_base + ring * (gap * 4)
            items_this_ring = min(m - placed, per_ring)
            
            for i in range(items_this_ring):
                if placed >= m:
                    break
                    
                node = nbrs[placed]
                theta = (i / float(items_this_ring)) * 2 * math.pi
                x = hub_x + math.cos(theta) * radius
                y = hub_y + math.sin(theta) * radius
                
                # Avoid overlaps
                attempts = 0
                while is_overlapping(x, y, min_dist=gap + 6) and attempts < 5:
                    radius += gap * 1.5
                    x = hub_x + math.cos(theta) * radius
                    y = hub_y + math.sin(theta) * radius
                    attempts += 1
                
                positions[node] = (x, y)
                placed += 1
            
            ring += 1

    return positions


def create_enhanced_network_with_search(sif_path, template='dark_modern', layout='spring', 
                                       hub_count=5, width=1400, height=1000, 
                                       node_shape='dot', node_size_multiplier=1.0, 
                                       edge_width=1, edge_type='dynamic', 
                                       show_labels=True, label_size=14,
                                       physics_enabled=None, static_layout=False,
                                       avoid_overlap=True, custom_palette=None,
                                       gravity_strength=-8000, spring_length=95,
                                       central_gravity=0.3, damping=0.09):
    """Create network with search functionality and enhanced features"""
    
    # Parse SIF file
    nodes, edges = parse_sif(sif_path)
    if not nodes:
        raise ValueError("No valid network data found in SIF file")
    
    # Create NetworkX graph
    G = nx.Graph()
    G.add_nodes_from(nodes)
    G.add_edges_from(edges)
    
    # Calculate node degrees
    degs = dict(G.degree())
    min_deg = min(degs.values()) if degs else 0
    max_deg = max(degs.values()) if degs else 0
    
    # Get template settings
    template_config = NETWORK_TEMPLATES.get(template, NETWORK_TEMPLATES['dark_modern'])
    
    # Override physics settings
    if static_layout:
        physics_enabled_final = False
    elif physics_enabled is not None:
        physics_enabled_final = physics_enabled
    else:
        physics_enabled_final = template_config['physics']
    
    # Create pyvis network
    net = Network(
        height=f'{height}px',
        width=f'{width}px',
        bgcolor=template_config['bgcolor'],
        font_color=template_config['font_color']
    )
    
    # Set layout algorithm with overlap avoidance
    if physics_enabled_final and not static_layout:
        net.barnes_hut()
    
    # Get color palette
    palette = custom_palette or COLOR_PALETTES.get(template, COLOR_PALETTES['dark_modern'])
    
    # Calculate positions based on layout choice with improved overlap avoidance
    if layout == 'circular':
        positions = place_neighbors_in_circles(G, degs, hub_count=hub_count)
        physics_enabled_final = False
    elif static_layout or avoid_overlap:
        # Use improved force-directed layout with better overlap avoidance
        positions = improved_force_directed_layout(G, iterations=300, k_factor=4.0, avoid_overlap=avoid_overlap)
        if static_layout:
            physics_enabled_final = False
    else:
        positions = None
    
    # Create node list for search functionality
    node_list = list(G.nodes())
    
    # Add nodes with enhanced customization and better spacing
    for node in G.nodes():
        degree = degs.get(node, 0)
        
        # Map degree to color
        if max_deg == min_deg:
            color_idx = 0
        else:
            t = (degree - min_deg) / (max_deg - min_deg)
            color_idx = int(t * (len(palette) - 1))
        
        color = palette[color_idx]
        # Increase minimum size and better scaling for readability
        base_size = max(12, int((12 + (degree * 3)) * node_size_multiplier))
        size = min(base_size, 50)  # Cap maximum size
        
        # Set position if using fixed layout
        node_kwargs = {
            'id': str(node),
            'color': color,
            'size': size,
            'shape': node_shape,
            'borderWidth': 2,
            'title': f"{node} (degree: {degree})"
        }
        
        # Add label if enabled with better font sizing
        if show_labels:
            node_kwargs['label'] = str(node)
            # Adjust font size based on node size for better readability
            font_size = max(label_size, int(size * 0.4))
            node_kwargs['font'] = {
                'size': font_size, 
                'color': template_config['font_color'],
                'strokeWidth': 2,
                'strokeColor': template_config['bgcolor']
            }
        else:
            node_kwargs['label'] = ''
        
        if positions and (static_layout or not physics_enabled_final):
            x, y = positions.get(node, (0, 0))
            node_kwargs.update({'x': int(x), 'y': int(y), 'fixed': True})
        
        net.add_node(node, **node_kwargs)
    
    # Add edges with customization
    edge_smooth_type = 'false' if edge_type == 'straight' else edge_type
    for u, v in G.edges():
        net.add_edge(u, v, 
                    color={'color': template_config['edge_color'], 
                           'highlight': template_config['highlight_color']},
                    width=edge_width,
                    smooth={'enabled': edge_type != 'straight', 'type': edge_smooth_type})
    
    # Enhanced visualization options with better overlap settings
    overlap_setting = 0.4 if avoid_overlap else 0.0
    
    options = {
        "nodes": {
            "borderWidth": 2,
            "borderWidthSelected": 4,
            "shadow": {'enabled': template != 'minimal_light', 'color': 'rgba(0,0,0,0.2)', 'size': 10},
            "font": {
                "color": template_config['font_color'],
                "size": label_size,
                "face": "Arial, sans-serif",
                "strokeWidth": 2,
                "strokeColor": template_config['bgcolor']
            },
            "chosen": {
                "node": True
            }
        },
        "edges": {
            "color": {
                "color": template_config['edge_color'],
                "highlight": template_config['highlight_color'],
                "hover": template_config['highlight_color']
            },
            "smooth": {"enabled": edge_type != 'straight', "type": edge_smooth_type},
            "shadow": {'enabled': template != 'minimal_light', 'color': 'rgba(0,0,0,0.1)', 'size': 5},
            "width": edge_width,
            "selectionWidth": edge_width + 2
        },
        "physics": {
            "enabled": physics_enabled_final,
            "barnesHut": {
                "gravitationalConstant": gravity_strength,
                "centralGravity": central_gravity,
                "springLength": spring_length * 1.5 if avoid_overlap else spring_length,
                "springConstant": 0.02 if avoid_overlap else 0.04,
                "damping": damping,
                "avoidOverlap": overlap_setting
            },
            "maxVelocity": 25,
            "minVelocity": 0.5,
            "stabilization": {"iterations": 200, "updateInterval": 25}
        },
        "interaction": {
            "hover": True,
            "hoverConnectedEdges": True,
            "tooltipDelay": 200,
            "dragNodes": not static_layout,
            "dragView": True,
            "zoomView": True,
            "multiselect": True,
            "keyboard": {"enabled": True, "speed": {"x": 10, "y": 10, "zoom": 0.02}}
        },
        "configure": {
            "enabled": False
        }
    }
    
    net.set_options(json.dumps(options))
    
    # Enhanced search functionality with high-quality image export
    search_script = f"""
    <style>
    .search-container {{
        position: absolute;
        top: 10px;
        left: 10px;
        z-index: 1000;
        background: rgba(255, 255, 255, 0.95);
        padding: 12px;
        border-radius: 8px;
        box-shadow: 0 4px 20px rgba(0,0,0,0.15);
        font-family: Arial, sans-serif;
    }}
    .search-input {{
        width: 220px;
        padding: 8px 12px;
        border: 1px solid #ccc;
        border-radius: 4px;
        margin-right: 8px;
        font-size: 14px;
    }}
    .search-btn, .clear-btn {{
        padding: 8px 14px;
        color: white;
        border: none;
        border-radius: 4px;
        cursor: pointer;
        font-size: 14px;
        margin-left: 4px;
    }}
    .search-btn {{ background: #007bff; }}
    .search-btn:hover {{ background: #0056b3; }}
    .clear-btn {{ background: #6c757d; }}
    .clear-btn:hover {{ background: #545b62; }}
    
    .download-container {{
        position: absolute;
        top: 10px;
        right: 10px;
        z-index: 1000;
        background: rgba(255, 255, 255, 0.95);
        padding: 12px;
        border-radius: 8px;
        box-shadow: 0 4px 20px rgba(0,0,0,0.15);
        font-family: Arial, sans-serif;
    }}
    .download-btn {{
        padding: 8px 14px;
        background: #28a745;
        color: white;
        border: none;
        border-radius: 4px;
        cursor: pointer;
        margin-left: 6px;
        font-size: 14px;
    }}
    .download-btn:hover {{ background: #1e7e34; }}
    
    .loading-overlay {{
        position: fixed;
        top: 0;
        left: 0;
        width: 100%;
        height: 100%;
        background: rgba(0,0,0,0.7);
        display: flex;
        justify-content: center;
        align-items: center;
        z-index: 10000;
        font-family: Arial, sans-serif;
    }}
    .loading-content {{
        background: white;
        padding: 30px;
        border-radius: 10px;
        text-align: center;
        box-shadow: 0 10px 30px rgba(0,0,0,0.3);
    }}
    .loading-spinner {{
        border: 4px solid #f3f3f3;
        border-top: 4px solid #3498db;
        border-radius: 50%;
        width: 40px;
        height: 40px;
        animation: spin 1s linear infinite;
        margin: 0 auto 20px;
    }}
    @keyframes spin {{
        0% {{ transform: rotate(0deg); }}
        100% {{ transform: rotate(360deg); }}
    }}
    </style>
    
    <div class="search-container">
        <input type="text" class="search-input" id="nodeSearch" placeholder="Search nodes..." />
        <button class="search-btn" onclick="searchNode()">Search</button>
        <button class="clear-btn" onclick="clearHighlight()">Clear</button>
    </div>
    
    <div class="download-container">
        <button class="download-btn" onclick="downloadHighRes('2K')">2K PNG</button>
        <button class="download-btn" onclick="downloadHighRes('4K')">4K PNG</button>
        <button class="download-btn" onclick="downloadHighRes('8K')">8K PNG</button>
    </div>
    
    <script>
    var searchNetwork = null;
    var searchNodes = null;
    var searchEdges = null;
    var originalNodeColors = {{}};
    var originalEdgeColors = {{}};
    
    document.addEventListener('DOMContentLoaded', function() {{
        setTimeout(function() {{
            if (typeof network !== 'undefined' && typeof nodes !== 'undefined' && typeof edges !== 'undefined') {{
                searchNetwork = network;
                searchNodes = nodes;
                searchEdges = edges;
                
                // Store original colors
                searchNodes.getIds().forEach(function(nodeId) {{
                    var node = searchNodes.get(nodeId);
                    originalNodeColors[nodeId] = {{
                        color: node.color,
                        font: node.font || {{color: '{template_config['font_color']}', size: {label_size}}}
                    }};
                }});
                
                searchEdges.getIds().forEach(function(edgeId) {{
                    var edge = searchEdges.get(edgeId);
                    originalEdgeColors[edgeId] = {{
                        color: edge.color,
                        width: edge.width
                    }};
                }});
                
                console.log('Search functionality initialized');
            }}
        }}, 3000);
        
        var searchInput = document.getElementById('nodeSearch');
        if (searchInput) {{
            searchInput.addEventListener('keypress', function(e) {{
                if (e.key === 'Enter') {{
                    searchNode();
                }}
            }});
        }}
    }});
    
    function searchNode() {{
        var searchTerm = document.getElementById('nodeSearch').value.toLowerCase().trim();
        if (!searchTerm) {{
            alert('Please enter a search term');
            return;
        }}
        
        if (!searchNetwork || !searchNodes) {{
            alert('Network not ready. Please wait for the visualization to fully load.');
            return;
        }}
        
        var nodeIds = searchNodes.getIds();
        var matchingNodes = nodeIds.filter(function(id) {{
            return id.toLowerCase().includes(searchTerm);
        }});
        
        if (matchingNodes.length === 0) {{
            alert('No nodes found matching: "' + searchTerm + '"');
            return;
        }}
        
        clearHighlight();
        
        var highlightNodes = new Set();
        var highlightEdges = new Set();
        var colorfulPalette = ['#ff4444', '#44ff44', '#4444ff', '#ffff44', '#ff44ff', '#44ffff', '#ff8844', '#44ff88', '#8844ff', '#ffaa44'];
        
        matchingNodes.forEach(function(nodeId, index) {{
            highlightNodes.add(nodeId);
            
            var connectedEdges = searchNetwork.getConnectedEdges(nodeId);
            connectedEdges.forEach(function(edgeId) {{
                highlightEdges.add(edgeId);
                var edge = searchEdges.get(edgeId);
                if (edge) {{
                    highlightNodes.add(edge.from);
                    highlightNodes.add(edge.to);
                }}
            }});
        }});
        
        // Update node appearance with colorful highlighting
        var nodeUpdate = [];
        var connectedNodeIndex = 0;
        nodeIds.forEach(function(nodeId) {{
            if (matchingNodes.includes(nodeId)) {{
                // Primary match - bright red with pulsing effect
                nodeUpdate.push({{
                    id: nodeId,
                    color: {{
                        background: '#ff0000', 
                        border: '#cc0000',
                        highlight: {{background: '#ff3333', border: '#ff0000'}}
                    }},
                    font: {{color: '#ffffff', size: {label_size + 4}, strokeWidth: 2, strokeColor: '#000000'}},
                    borderWidth: 4,
                    shadow: {{enabled: true, color: '#ff0000', size: 15, x: 0, y: 0}}
                }});
            }} else if (highlightNodes.has(nodeId)) {{
                // Connected nodes - use colorful palette
                var colorIndex = connectedNodeIndex % colorfulPalette.length;
                var nodeColor = colorfulPalette[colorIndex];
                nodeUpdate.push({{
                    id: nodeId,
                    color: {{
                        background: nodeColor, 
                        border: darkenColor(nodeColor, 20),
                        highlight: {{background: lightenColor(nodeColor, 20), border: nodeColor}}
                    }},
                    font: {{color: '#ffffff', size: {label_size + 2}, strokeWidth: 2, strokeColor: '#000000'}},
                    borderWidth: 3,
                    shadow: {{enabled: true, color: nodeColor, size: 10, x: 0, y: 0}}
                }});
                connectedNodeIndex++;
            }} else {{
                // Dim other nodes
                nodeUpdate.push({{
                    id: nodeId,
                    color: {{background: '#e0e0e0', border: '#cccccc'}},
                    font: {{color: '#999999', size: {label_size - 2}}},
                    borderWidth: 1
                }});
            }}
        }});
        searchNodes.update(nodeUpdate);
        
        // Update edge appearance with colorful highlighting
        var edgeUpdate = [];
        var edgeColorIndex = 0;
        searchEdges.getIds().forEach(function(edgeId) {{
            if (highlightEdges.has(edgeId)) {{
                var edgeColorIdx = edgeColorIndex % colorfulPalette.length;
                var edgeColor = colorfulPalette[edgeColorIdx];
                edgeUpdate.push({{
                    id: edgeId,
                    color: {{
                        color: edgeColor, 
                        highlight: lightenColor(edgeColor, 30),
                        hover: lightenColor(edgeColor, 40)
                    }},
                    width: {edge_width + 3},
                    shadow: {{enabled: true, color: edgeColor, size: 5, x: 0, y: 0}}
                }});
                edgeColorIndex++;
            }} else {{
                edgeUpdate.push({{
                    id: edgeId,
                    color: {{color: '#f0f0f0'}},
                    width: 1
                }});
            }}
        }});
        searchEdges.update(edgeUpdate);
        
        // Focus on first match with smooth animation
        if (matchingNodes.length > 0) {{
            searchNetwork.focus(matchingNodes[0], {{
                scale: 1.5,
                animation: {{duration: 1500, easingFunction: 'easeInOutQuint'}}
            }});
        }}
        
        // Show isolation options
        showIsolationPanel(matchingNodes, Array.from(highlightNodes), Array.from(highlightEdges));
        
        console.log('Found and highlighted ' + matchingNodes.length + ' matching nodes with ' + highlightNodes.size + ' connected nodes');
    }}
    
    // Helper functions for color manipulation
    function darkenColor(color, percent) {{
        var hex = color.replace('#', '');
        var r = Math.max(0, parseInt(hex.substr(0, 2), 16) - (255 * percent / 100));
        var g = Math.max(0, parseInt(hex.substr(2, 2), 16) - (255 * percent / 100));
        var b = Math.max(0, parseInt(hex.substr(4, 2), 16) - (255 * percent / 100));
        return '#' + Math.round(r).toString(16).padStart(2, '0') + 
               Math.round(g).toString(16).padStart(2, '0') + 
               Math.round(b).toString(16).padStart(2, '0');
    }}
    
    function lightenColor(color, percent) {{
        var hex = color.replace('#', '');
        var r = Math.min(255, parseInt(hex.substr(0, 2), 16) + (255 * percent / 100));
        var g = Math.min(255, parseInt(hex.substr(2, 2), 16) + (255 * percent / 100));
        var b = Math.min(255, parseInt(hex.substr(4, 2), 16) + (255 * percent / 100));
        return '#' + Math.round(r).toString(16).padStart(2, '0') + 
               Math.round(g).toString(16).padStart(2, '0') + 
               Math.round(b).toString(16).padStart(2, '0');
    }}
    
    function showIsolationPanel(matchingNodes, allHighlightNodes, highlightEdges) {{
        // Remove existing isolation panel
        var existingPanel = document.getElementById('isolationPanel');
        if (existingPanel) {{
            existingPanel.remove();
        }}
        
        var panel = document.createElement('div');
        panel.id = 'isolationPanel';
        panel.style.cssText = `
            position: absolute;
            top: 70px;
            left: 10px;
            z-index: 1000;
            background: rgba(255, 255, 255, 0.98);
            padding: 15px;
            border-radius: 10px;
            box-shadow: 0 6px 30px rgba(0,0,0,0.2);
            font-family: Arial, sans-serif;
            min-width: 320px;
            max-width: 400px;
            border: 2px solid #007bff;
            max-height: 80vh;
            overflow-y: auto;
        `;
        
        panel.innerHTML = `
            <div style="display: flex; justify-content: between; align-items: center; margin-bottom: 15px;">
                <h4 style="margin: 0; color: #007bff; flex-grow: 1;">🔍 Subnetwork Controls</h4>
                <button onclick="toggleStylePanel()" style="
                    padding: 5px 10px;
                    background: #17a2b8;
                    color: white;
                    border: none;
                    border-radius: 4px;
                    cursor: pointer;
                    font-size: 12px;
                ">🎨 Styles</button>
            </div>
            
            <div style="background: #f8f9fa; padding: 10px; border-radius: 5px; margin-bottom: 15px;">
                <p style="margin: 5px 0; font-size: 14px;">
                    <strong>📊 Selection Info:</strong><br>
                    <span style="color: #dc3545;">●</span> Found: ${{matchingNodes.length}} matching node(s)<br>
                    <span style="color: #28a745;">●</span> Connected: ${{allHighlightNodes.length - matchingNodes.length}} neighbor(s)<br>
                    <span style="color: #ffc107;">●</span> Edges: ${{highlightEdges.length}} connection(s)
                </p>
            </div>
            
            <!-- Style Controls Panel (Initially Hidden) -->
            <div id="stylePanel" style="display: none; background: #fff; border: 1px solid #dee2e6; border-radius: 8px; padding: 15px; margin-bottom: 15px;">
                <h5 style="margin: 0 0 15px 0; color: #495057; border-bottom: 1px solid #dee2e6; padding-bottom: 8px;">🎨 Styling Options</h5>
                
                <!-- Node Styling -->
                <div style="margin-bottom: 15px;">
                    <h6 style="margin: 0 0 8px 0; color: #6c757d;">🔵 Node Settings</h6>
                    
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 10px;">
                        <div>
                            <label style="font-size: 12px; color: #6c757d;">Match Color:</label>
                            <input type="color" id="matchNodeColor" value="#ff0000" style="width: 100%; height: 30px; border: none; border-radius: 4px;">
                        </div>
                        <div>
                            <label style="font-size: 12px; color: #6c757d;">Neighbor Color:</label>
                            <input type="color" id="neighborNodeColor" value="#00aa00" style="width: 100%; height: 30px; border: none; border-radius: 4px;">
                        </div>
                    </div>
                    
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 10px;">
                        <div>
                            <label style="font-size: 12px; color: #6c757d;">Node Size:</label>
                            <input type="range" id="nodeSize" min="10" max="80" value="30" style="width: 100%;">
                            <span id="nodeSizeValue" style="font-size: 11px; color: #6c757d;">30px</span>
                        </div>
                        <div>
                            <label style="font-size: 12px; color: #6c757d;">Border Width:</label>
                            <input type="range" id="nodeBorder" min="1" max="8" value="3" style="width: 100%;">
                            <span id="nodeBorderValue" style="font-size: 11px; color: #6c757d;">3px</span>
                        </div>
                    </div>
                    
                    <div style="margin-bottom: 10px;">
                        <label style="font-size: 12px; color: #6c757d;">
                            <input type="checkbox" id="nodeGlow" checked> Enable Glow Effect
                        </label>
                    </div>
                </div>
                
                <!-- Edge Styling -->
                <div style="margin-bottom: 15px;">
                    <h6 style="margin: 0 0 8px 0; color: #6c757d;">📏 Edge Settings</h6>
                    
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 10px;">
                        <div>
                            <label style="font-size: 12px; color: #6c757d;">Edge Color:</label>
                            <input type="color" id="edgeColor" value="#ff6600" style="width: 100%; height: 30px; border: none; border-radius: 4px;">
                        </div>
                        <div>
                            <label style="font-size: 12px; color: #6c757d;">Edge Width:</label>
                            <input type="range" id="edgeWidth" min="1" max="10" value="4" style="width: 100%;">
                            <span id="edgeWidthValue" style="font-size: 11px; color: #6c757d;">4px</span>
                        </div>
                    </div>
                    
                    <div style="margin-bottom: 10px;">
                        <label style="font-size: 12px; color: #6c757d;">Edge Style:</label>
                        <select id="edgeStyle" style="width: 100%; padding: 4px; border: 1px solid #ccc; border-radius: 4px;">
                            <option value="solid">Solid</option>
                            <option value="dashed">Dashed</option>
                            <option value="dotted">Dotted</option>
                        </select>
                    </div>
                    
                    <div style="margin-bottom: 10px;">
                        <label style="font-size: 12px; color: #6c757d;">
                            <input type="checkbox" id="edgeArrows" checked> Show Arrows
                        </label>
                    </div>
                </div>
                
                <!-- Font Styling -->
                <div style="margin-bottom: 15px;">
                    <h6 style="margin: 0 0 8px 0; color: #6c757d;">🔤 Font Settings</h6>
                    
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 10px;">
                        <div>
                            <label style="font-size: 12px; color: #6c757d;">Font Color:</label>
                            <input type="color" id="fontColor" value="#ffffff" style="width: 100%; height: 30px; border: none; border-radius: 4px;">
                        </div>
                        <div>
                            <label style="font-size: 12px; color: #6c757d;">Font Size:</label>
                            <input type="range" id="fontSize" min="8" max="24" value="14" style="width: 100%;">
                            <span id="fontSizeValue" style="font-size: 11px; color: #6c757d;">14px</span>
                        </div>
                    </div>
                    
                    <div style="margin-bottom: 10px;">
                        <label style="font-size: 12px; color: #6c757d;">Font Family:</label>
                        <select id="fontFamily" style="width: 100%; padding: 4px; border: 1px solid #ccc; border-radius: 4px;">
                            <option value="Arial">Arial</option>
                            <option value="Helvetica">Helvetica</option>
                            <option value="Times New Roman">Times New Roman</option>
                            <option value="Courier New">Courier New</option>
                            <option value="Verdana">Verdana</option>
                        </select>
                    </div>
                </div>
                
                <!-- Background & Layout -->
                <div style="margin-bottom: 15px;">
                    <h6 style="margin: 0 0 8px 0; color: #6c757d;">🌈 Background & Layout</h6>
                    
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 10px;">
                        <div>
                            <label style="font-size: 12px; color: #6c757d;">Background:</label>
                            <input type="color" id="backgroundColor" value="#ffffff" style="width: 100%; height: 30px; border: none; border-radius: 4px;">
                        </div>
                        <div>
                            <label style="font-size: 12px; color: #6c757d;">Layout:</label>
                            <select id="layoutType" style="width: 100%; padding: 4px; border: 1px solid #ccc; border-radius: 4px;">
                                <option value="current">Current</option>
                                <option value="circular">Circular</option>
                                <option value="hierarchical">Hierarchical</option>
                                <option value="random">Random</option>
                            </select>
                        </div>
                    </div>
                </div>
                
                <!-- Style Presets -->
                <div style="margin-bottom: 15px;">
                    <h6 style="margin: 0 0 8px 0; color: #6c757d;">🎭 Style Presets</h6>
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 5px;">
                        <button onclick="applyStylePreset('modern')" style="padding: 5px; background: linear-gradient(45deg, #667eea 0%, #764ba2 100%); color: white; border: none; border-radius: 4px; font-size: 11px; cursor: pointer;">Modern</button>
                        <button onclick="applyStylePreset('classic')" style="padding: 5px; background: linear-gradient(45deg, #f093fb 0%, #f5576c 100%); color: white; border: none; border-radius: 4px; font-size: 11px; cursor: pointer;">Classic</button>
                        <button onclick="applyStylePreset('scientific')" style="padding: 5px; background: linear-gradient(45deg, #4facfe 0%, #00f2fe 100%); color: white; border: none; border-radius: 4px; font-size: 11px; cursor: pointer;">Scientific</button>
                        <button onclick="applyStylePreset('dark')" style="padding: 5px; background: linear-gradient(45deg, #434343 0%, #000000 100%); color: white; border: none; border-radius: 4px; font-size: 11px; cursor: pointer;">Dark</button>
                    </div>
                </div>
                
                <button onclick="applyCurrentStyles()" style="
                    width: 100%;
                    padding: 10px;
                    background: linear-gradient(45deg, #28a745, #20c997);
                    color: white;
                    border: none;
                    border-radius: 5px;
                    cursor: pointer;
                    font-weight: bold;
                    margin-bottom: 10px;
                ">✨ Apply Styles</button>
                
                <button onclick="resetToDefault()" style="
                    width: 100%;
                    padding: 8px;
                    background: #6c757d;
                    color: white;
                    border: none;
                    border-radius: 5px;
                    cursor: pointer;
                    font-size: 12px;
                ">🔄 Reset to Default</button>
            </div>
            
            <div style="margin-top: 15px;">
                <button onclick="isolateSubnetwork()" style="
                    padding: 8px 12px;
                    background: linear-gradient(45deg, #28a745, #20c997);
                    color: white;
                    border: none;
                    border-radius: 4px;
                    cursor: pointer;
                    margin-right: 8px;
                    font-size: 14px;
                ">🌐 Isolate Network</button>
                <button onclick="exportSubnetwork()" style="
                    padding: 8px 12px;
                    background: linear-gradient(45deg, #17a2b8, #20c997);
                    color: white;
                    border: none;
                    border-radius: 4px;
                    cursor: pointer;
                    margin-right: 8px;
                    font-size: 14px;
                ">💾 Export SIF</button>
                <button onclick="closeIsolationPanel()" style="
                    padding: 8px 12px;
                    background: #6c757d;
                    color: white;
                    border: none;
                    border-radius: 4px;
                    cursor: pointer;
                    font-size: 14px;
                ">✖ Close</button>
            </div>
        `;
        
        document.body.appendChild(panel);
        
        // Add event listeners for real-time updates
        setupStyleEventListeners();
        
        // Store data for isolation functions
        window.currentSelection = {{
            matchingNodes: matchingNodes,
            allNodes: allHighlightNodes,
            edges: highlightEdges
        }};
    }}
    
    function toggleStylePanel() {{
        var stylePanel = document.getElementById('stylePanel');
        if (stylePanel) {{
            stylePanel.style.display = stylePanel.style.display === 'none' ? 'block' : 'none';
        }}
    }}
    
    function setupStyleEventListeners() {{
        // Real-time range input updates
        ['nodeSize', 'nodeBorder', 'edgeWidth', 'fontSize'].forEach(function(id) {{
            var element = document.getElementById(id);
            if (element) {{
                element.addEventListener('input', function() {{
                    document.getElementById(id + 'Value').textContent = this.value + 'px';
                }});
            }}
        }});
    }}
    
    function applyCurrentStyles() {{
        if (!window.currentSelection || !searchNodes || !searchEdges) return;
        
        var selection = window.currentSelection;
        
        // Get style values
        var matchColor = document.getElementById('matchNodeColor').value;
        var neighborColor = document.getElementById('neighborNodeColor').value;
        var nodeSize = parseInt(document.getElementById('nodeSize').value);
        var nodeBorder = parseInt(document.getElementById('nodeBorder').value);
        var nodeGlow = document.getElementById('nodeGlow').checked;
        var edgeColor = document.getElementById('edgeColor').value;
        var edgeWidth = parseInt(document.getElementById('edgeWidth').value);
        var fontColor = document.getElementById('fontColor').value;
        var fontSize = parseInt(document.getElementById('fontSize').value);
        var fontFamily = document.getElementById('fontFamily').value;
        
        // Apply to nodes
        var nodeUpdate = [];
        searchNodes.getIds().forEach(function(nodeId) {{
            if (selection.allNodes.includes(nodeId)) {{
                var isMatching = selection.matchingNodes.includes(nodeId);
                var color = isMatching ? matchColor : neighborColor;
                
                nodeUpdate.push({{
                    id: nodeId,
                    hidden: false,
                    size: nodeSize + (isMatching ? 10 : 0),
                    color: {{
                        background: color,
                        border: darkenColor(color, 20)
                    }},
                    font: {{
                        color: fontColor,
                        size: fontSize + (isMatching ? 4 : 0),
                        face: fontFamily,
                        strokeWidth: 1,
                        strokeColor: '#000000'
                    }},
                    borderWidth: nodeBorder + (isMatching ? 2 : 0),
                    shadow: nodeGlow ? {{
                        enabled: true,
                        color: color,
                        size: 15 + (isMatching ? 10 : 0),
                        x: 0,
                        y: 0
                    }} : {{enabled: false}}
                }});
            }} else {{
                nodeUpdate.push({{
                    id: nodeId,
                    hidden: true
                }});
            }}
        }});
        searchNodes.update(nodeUpdate);
        
        // Apply to edges
        var edgeUpdate = [];
        searchEdges.getIds().forEach(function(edgeId) {{
            if (selection.edges.includes(edgeId)) {{
                edgeUpdate.push({{
                    id: edgeId,
                    hidden: false,
                    color: {{
                        color: edgeColor,
                        highlight: lightenColor(edgeColor, 20),
                        hover: lightenColor(edgeColor, 30)
                    }},
                    width: edgeWidth,
                    shadow: {{
                        enabled: true,
                        color: edgeColor,
                        size: 5,
                        x: 0,
                        y: 0
                    }}
                }});
            }} else {{
                edgeUpdate.push({{
                    id: edgeId,
                    hidden: true
                }});
            }}
        }});
        searchEdges.update(edgeUpdate);
        
        // Apply background color
        var bgColor = document.getElementById('backgroundColor').value;
        document.getElementById('mynetworkid').style.background = bgColor;
        
        // Apply layout if changed
        var layoutType = document.getElementById('layoutType').value;
        if (layoutType !== 'current') {{
            applyLayout(layoutType);
        }}
        
        console.log('Applied custom styles to isolated subnetwork');
    }}
    
    function applyStylePreset(preset) {{
        var presets = {{
            'modern': {{
                matchColor: '#6366f1',
                neighborColor: '#10b981',
                edgeColor: '#8b5cf6',
                backgroundColor: '#f8fafc',
                fontColor: '#ffffff',
                fontSize: 14,
                nodeSize: 35,
                edgeWidth: 3
            }},
            'classic': {{
                matchColor: '#dc2626',
                neighborColor: '#2563eb',
                edgeColor: '#7c3aed',
                backgroundColor: '#ffffff',
                fontColor: '#ffffff',
                fontSize: 12,
                nodeSize: 30,
                edgeWidth: 2
            }},
            'scientific': {{
                matchColor: '#0891b2',
                neighborColor: '#059669',
                edgeColor: '#4338ca',
                backgroundColor: '#f1f5f9',
                fontColor: '#1e293b',
                fontSize: 13,
                nodeSize: 28,
                edgeWidth: 2
            }},
            'dark': {{
                matchColor: '#ef4444',
                neighborColor: '#22c55e',
                edgeColor: '#a855f7',
                backgroundColor: '#1e293b',
                fontColor: '#f8fafc',
                fontSize: 15,
                nodeSize: 32,
                edgeWidth: 3
            }}
        }};
        
        var style = presets[preset];
        if (style) {{
            document.getElementById('matchNodeColor').value = style.matchColor;
            document.getElementById('neighborNodeColor').value = style.neighborColor;
            document.getElementById('edgeColor').value = style.edgeColor;
            document.getElementById('backgroundColor').value = style.backgroundColor;
            document.getElementById('fontColor').value = style.fontColor;
            document.getElementById('fontSize').value = style.fontSize;
            document.getElementById('nodeSize').value = style.nodeSize;
            document.getElementById('edgeWidth').value = style.edgeWidth;
            
            // Update range display values
            document.getElementById('fontSizeValue').textContent = style.fontSize + 'px';
            document.getElementById('nodeSizeValue').textContent = style.nodeSize + 'px';
            document.getElementById('edgeWidthValue').textContent = style.edgeWidth + 'px';
            
            // Auto-apply the preset
            applyCurrentStyles();
        }}
    }}
    
    function resetToDefault() {{
        document.getElementById('matchNodeColor').value = '#ff0000';
        document.getElementById('neighborNodeColor').value = '#00aa00';
        document.getElementById('edgeColor').value = '#ff6600';
        document.getElementById('backgroundColor').value = '#ffffff';
        document.getElementById('fontColor').value = '#ffffff';
        document.getElementById('fontSize').value = 14;
        document.getElementById('nodeSize').value = 30;
        document.getElementById('edgeWidth').value = 4;
        document.getElementById('nodeBorder').value = 3;
        document.getElementById('nodeGlow').checked = true;
        document.getElementById('fontFamily').value = 'Arial';
        document.getElementById('layoutType').value = 'current';
        
        // Update display values
        document.getElementById('fontSizeValue').textContent = '14px';
        document.getElementById('nodeSizeValue').textContent = '30px';
        document.getElementById('edgeWidthValue').textContent = '4px';
        document.getElementById('nodeBorderValue').textContent = '3px';
        
        applyCurrentStyles();
    }}
    
    function applyLayout(layoutType) {{
        if (!window.currentSelection || !searchNetwork) return;
        
        var selection = window.currentSelection;
        var options = {{}};
        
        switch(layoutType) {{
            case 'circular':
                var nodes = selection.allNodes;
                var positions = {{}};
                var radius = Math.max(200, nodes.length * 30);
                
                nodes.forEach(function(nodeId, index) {{
                    var angle = (2 * Math.PI * index) / nodes.length;
                    positions[nodeId] = {{
                        x: radius * Math.cos(angle),
                        y: radius * Math.sin(angle)
                    }};
                }});
                
                var nodeUpdate = nodes.map(function(nodeId) {{
                    return {{
                        id: nodeId,
                        x: positions[nodeId].x,
                        y: positions[nodeId].y,
                        fixed: true
                    }};
                }});
                searchNodes.update(nodeUpdate);
                break;
                
            case 'hierarchical':
                options = {{
                    layout: {{
                        hierarchical: {{
                            enabled: true,
                            levelSeparation: 150,
                            nodeSpacing: 100,
                            treeSpacing: 200,
                            blockShifting: true,
                            edgeMinimization: true,
                            parentCentralization: true,
                            direction: 'UD'
                        }}
                    }}
                }};
                searchNetwork.setOptions(options);
                break;
                
            case 'random':
                var nodeUpdate = selection.allNodes.map(function(nodeId) {{
                    return {{
                        id: nodeId,
                        x: (Math.random() - 0.5) * 1000,
                        y: (Math.random() - 0.5) * 1000,
                        fixed: false
                    }};
                }});
                searchNodes.update(nodeUpdate);
                break;
        }}
        
        // Fit network after layout change
        setTimeout(function() {{
            searchNetwork.fit({{
                nodes: selection.allNodes,
                animation: {{duration: 1000}}
            }});
        }}, 100);
    }}
    
    function clearHighlight() {{
        if (!searchNodes || !searchEdges) return;
        
        var nodeIds = searchNodes.getIds();
        var nodeUpdate = nodeIds.map(function(nodeId) {{
            var original = originalNodeColors[nodeId];
            return {{
                id: nodeId,
                color: original ? original.color : {{background: '{palette[0]}', border: '#333333'}},
                font: original ? original.font : {{color: '{template_config['font_color']}', size: {label_size}}}
            }};
        }});
        searchNodes.update(nodeUpdate);
        
        var edgeIds = searchEdges.getIds();
        var edgeUpdate = edgeIds.map(function(edgeId) {{
            var original = originalEdgeColors[edgeId];
            return {{
                id: edgeId,
                color: original ? original.color : {{color: '{template_config['edge_color']}'}},
                width: original ? original.width : {edge_width}
            }};
        }});
        searchEdges.update(edgeUpdate);
        
        // Close isolation panel when clearing
        closeIsolationPanel();
    }}
    
    function showLoading(message) {{
        var overlay = document.createElement('div');
        overlay.className = 'loading-overlay';
        overlay.id = 'loadingOverlay';
        overlay.innerHTML = '<div class="loading-content"><div class="loading-spinner"></div><h3>' + message + '</h3><p>This may take a few seconds...</p></div>';
        document.body.appendChild(overlay);
    }}
    
    function hideLoading() {{
        var overlay = document.getElementById('loadingOverlay');
        if (overlay) {{
            document.body.removeChild(overlay);
        }}
    }}
    
    function downloadHighRes(resolution) {{
        var dimensions = {{
            '2K': {{width: 4096, height: 3072, scale: 4}},      // True 2K (4x current)
            '4K': {{width: 7680, height: 5760, scale: 8}},      // True 4K (8x current)
            '8K': {{width: 15360, height: 11520, scale: 16}}    // True 8K (16x current)
        }};
        
        var dim = dimensions[resolution];
        showLoading('Generating ' + resolution + ' ultra high-resolution image');
        
        // Wait for network to stabilize before capture
        setTimeout(function() {{
            try {{
                var canvas = document.querySelector('#mynetworkid canvas');
                if (!canvas) {{
                    canvas = document.querySelector('canvas');
                }}
                
                if (!canvas) {{
                    hideLoading();
                    alert('Network canvas not found. Please wait for the network to fully load.');
                    return;
                }}
                
                // Create ultra high-resolution canvas with proper scaling
                var highResCanvas = document.createElement('canvas');
                var ctx = highResCanvas.getContext('2d');
                
                // Set ultra high canvas dimensions
                highResCanvas.width = dim.width;
                highResCanvas.height = dim.height;
                
                // Fill background with template color
                ctx.fillStyle = '{template_config['bgcolor']}';
                ctx.fillRect(0, 0, dim.width, dim.height);
                
                // Configure ultra high-quality rendering settings
                ctx.imageSmoothingEnabled = false;           // Crisp pixel-perfect edges
                ctx.textRenderingOptimization = 'optimizeQuality';
                ctx.mozImageSmoothingEnabled = false;        // Firefox
                ctx.webkitImageSmoothingEnabled = false;     // WebKit
                ctx.msImageSmoothingEnabled = false;         // IE
                
                // Calculate ultra high-resolution scaling factors
                var scaleX = dim.width / canvas.width;
                var scaleY = dim.height / canvas.height;
                
                // Apply ultra high scaling and draw with maximum quality
                ctx.save();
                ctx.scale(scaleX, scaleY);
                
                // Use high-quality image drawing
                ctx.globalCompositeOperation = 'source-over';
                ctx.drawImage(canvas, 0, 0);
                ctx.restore();
                
                // Convert to ultra high-quality blob
                highResCanvas.toBlob(function(blob) {{
                    if (!blob) {{
                        hideLoading();
                        alert('Failed to generate image blob. Try a smaller resolution.');
                        return;
                    }}
                    
                    var url = URL.createObjectURL(blob);
                    var a = document.createElement('a');
                    a.style.display = 'none';
                    a.href = url;
                    a.download = 'network_ultra_' + resolution.toLowerCase() + '_' + dim.width + 'x' + dim.height + '_' + new Date().toISOString().slice(0,19).replace(/:/g, '-') + '.png';
                    document.body.appendChild(a);
                    a.click();
                    
                    setTimeout(function() {{
                        URL.revokeObjectURL(url);
                        document.body.removeChild(a);
                        hideLoading();
                        
                        // Show success message with file info
                        var sizeInfo = (blob.size / 1024 / 1024).toFixed(2);
                        alert('Successfully generated ' + resolution + ' image!\\n' +
                              'Resolution: ' + dim.width + 'x' + dim.height + '\\n' +
                              'File size: ~' + sizeInfo + ' MB\\n' +
                              'Check your Downloads folder.');
                    }}, 100);
                }}, 'image/png', 1.0);  // Maximum quality PNG
                
            }} catch (error) {{
                console.error('Ultra high-res export error:', error);
                hideLoading();
                
                if (error.name === 'NS_ERROR_OUT_OF_MEMORY' || error.message.includes('memory')) {{
                    alert('Out of memory error for ' + resolution + ' resolution.\\n\\n' +
                          'Try closing other browser tabs and use a smaller resolution.\\n' +
                          'Current attempt: ' + dim.width + 'x' + dim.height + ' pixels');
                }} else {{
                    alert('Error generating ultra high-res image: ' + error.message + '\\n\\n' +
                          'Try using your browser\\'s screenshot feature or a smaller resolution.');
                }}
            }}
        }}, 1500);  // Longer wait for ultra high-res processing
    }}
    
    function isolateSubnetwork() {{
        if (!window.currentSelection) {{
            alert('No selection available');
            return;
        }}
        
        var selection = window.currentSelection;
        
        // Hide all non-selected elements
        var allNodeIds = searchNodes.getIds();
        var nodeUpdate = [];
        
        allNodeIds.forEach(function(nodeId) {{
            if (selection.allNodes.includes(nodeId)) {{
                // Keep selected nodes visible - enhance them further
                var isMatching = selection.matchingNodes.includes(nodeId);
                nodeUpdate.push({{
                    id: nodeId,
                    hidden: false,
                    physics: true,
                    color: isMatching ? 
                        {{background: '#ff0000', border: '#cc0000'}} : 
                        {{background: '#00aa00', border: '#008800'}},
                    font: {{color: '#ffffff', size: isMatching ? {label_size + 6} : {label_size + 3}, strokeWidth: 2, strokeColor: '#000000'}},
                    borderWidth: isMatching ? 5 : 3,
                    shadow: {{enabled: true, color: isMatching ? '#ff0000' : '#00aa00', size: 20, x: 0, y: 0}}
                }});
            }} else {{
                // Hide non-selected nodes
                nodeUpdate.push({{
                    id: nodeId,
                    hidden: true,
                    physics: false
                }});
            }}
        }});
        searchNodes.update(nodeUpdate);
        
        // Update edges - show only selected ones
        var allEdgeIds = searchEdges.getIds();
        var edgeUpdate = [];
        
        allEdgeIds.forEach(function(edgeId) {{
            if (selection.edges.includes(edgeId)) {{
                edgeUpdate.push({{
                    id: edgeId,
                    hidden: false,
                    color: {{color: '#ff6600', highlight: '#ff8833', hover: '#ffaa44'}},
                    width: {edge_width + 4},
                    shadow: {{enabled: true, color: '#ff6600', size: 8, x: 0, y: 0}}
                }});
            }} else {{
                edgeUpdate.push({{
                    id: edgeId,
                    hidden: true
                }});
            }}
        }});
        searchEdges.update(edgeUpdate);
        
        // Fit the isolated network
        var visibleNodes = selection.allNodes;
        if (visibleNodes.length > 0) {{
            searchNetwork.fit({{
                nodes: visibleNodes,
                animation: {{
                    duration: 2000,
                    easingFunction: 'easeInOutQuart'
                }}
            }});
        }}
        
        // Update isolation panel
        updateIsolationPanel('isolated');
        
        console.log('Isolated subnetwork with ' + selection.allNodes.length + ' nodes and ' + selection.edges.length + ' edges');
    }}
    
    function exportSubnetwork() {{
        if (!window.currentSelection) {{
            alert('No selection available');
            return;
        }}
        
        var selection = window.currentSelection;
        
        // Create subnetwork data
        var subnetworkData = {{
            nodes: [],
            edges: []
        }};
        
        // Get node data
        selection.allNodes.forEach(function(nodeId) {{
            var node = searchNodes.get(nodeId);
            if (node) {{
                subnetworkData.nodes.push({{
                    id: node.id,
                    label: node.label || node.id,
                    title: node.title || '',
                    color: node.color,
                    size: node.size
                }});
            }}
        }});
        
        // Get edge data
        selection.edges.forEach(function(edgeId) {{
            var edge = searchEdges.get(edgeId);
            if (edge && selection.allNodes.includes(edge.from) && selection.allNodes.includes(edge.to)) {{
                subnetworkData.edges.push({{
                    from: edge.from,
                    to: edge.to,
                    color: edge.color,
                    width: edge.width
                }});
            }}
        }});
        
        // Create SIF format export
        var sifContent = '';
        subnetworkData.edges.forEach(function(edge) {{
            sifContent += edge.from + '\\tinteracts_with\\t' + edge.to + '\\n';
        }});
        
        // Create downloadable file
        var blob = new Blob([sifContent], {{type: 'text/plain'}});
        var url = URL.createObjectURL(blob);
        var a = document.createElement('a');
        a.style.display = 'none';
        a.href = url;
        a.download = 'subnetwork_' + selection.matchingNodes[0] + '_' + new Date().toISOString().slice(0,10) + '.sif';
        document.body.appendChild(a);
        a.click();
        
        setTimeout(function() {{
            URL.revokeObjectURL(url);
            document.body.removeChild(a);
            alert('Subnetwork exported successfully!\\n' + 
                  'Nodes: ' + subnetworkData.nodes.length + '\\n' +
                  'Edges: ' + subnetworkData.edges.length);
        }}, 100);
    }}
    
    function restoreFullNetwork() {{
        // Restore all nodes and edges
        var allNodeIds = searchNodes.getIds();
        var nodeUpdate = allNodeIds.map(function(nodeId) {{
            var original = originalNodeColors[nodeId];
            return {{
                id: nodeId,
                hidden: false,
                physics: true,
                color: original ? original.color : {{background: '{palette[0]}', border: '#333333'}},
                font: original ? original.font : {{color: '{template_config['font_color']}', size: {label_size}}},
                borderWidth: 2,
                shadow: {{enabled: false}}
            }};
        }});
        searchNodes.update(nodeUpdate);
        
        var allEdgeIds = searchEdges.getIds();
        var edgeUpdate = allEdgeIds.map(function(edgeId) {{
            var original = originalEdgeColors[edgeId];
            return {{
                id: edgeId,
                hidden: false,
                color: original ? original.color : {{color: '{template_config['edge_color']}'}},
                width: original ? original.width : {edge_width},
                shadow: {{enabled: false}}
            }};
        }});
        searchEdges.update(edgeUpdate);
        
        // Fit full network
        searchNetwork.fit({{
            animation: {{
                duration: 1500,
                easingFunction: 'easeInOutQuad'
            }}
        }});
        
        closeIsolationPanel();
    }}
    
    function updateIsolationPanel(mode) {{
        var panel = document.getElementById('isolationPanel');
        if (!panel) return;
        
        if (mode === 'isolated') {{
            var restoreButton = '<button onclick="restoreFullNetwork()" style="padding: 8px 12px; background: #dc3545; color: white; border: none; border-radius: 4px; cursor: pointer; margin-right: 8px; font-size: 14px;">🔄 Restore Full Network</button>';
            var buttonContainer = panel.querySelector('div:last-child');
            if (buttonContainer) {{
                buttonContainer.innerHTML = restoreButton + buttonContainer.innerHTML;
            }}
        }}
    }}
    
    function closeIsolationPanel() {{
        var panel = document.getElementById('isolationPanel');
        if (panel) {{
            panel.remove();
        }}
        window.currentSelection = null;
    }}
    </script>
    """
    
    return net, G, search_script, node_list


@app.route('/upload', methods=['POST'])
def upload_file():
    """Enhanced file upload with all new parameters including static layout and overlap avoidance"""
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file selected'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if file and allowed_file(file.filename):
        # Generate unique filename
        file_id = str(uuid.uuid4())
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], f"{file_id}_{filename}")
        file.save(filepath)
        
        try:
            # Get enhanced form parameters
            template = request.form.get('template', 'light_clean')
            layout = request.form.get('layout', 'spring')
            hub_count = int(request.form.get('hub_count', 5))
            width = int(request.form.get('width', 1400))
            height = int(request.form.get('height', 1000))
            
            # New parameters for enhanced features
            node_shape = request.form.get('node_shape', 'dot')
            node_size = float(request.form.get('node_size', 1.0))
            edge_width = int(request.form.get('edge_width', 1))
            edge_type = request.form.get('edge_type', 'dynamic')
            show_labels = request.form.get('show_labels', 'true') == 'true'
            label_size = int(request.form.get('label_size', 14))
            physics_enabled = request.form.get('physics_enabled') == 'true' if request.form.get('physics_enabled') else None
            
            # NEW: Static layout and overlap avoidance options
            static_layout = request.form.get('static_layout', 'false') == 'true'
            avoid_overlap = request.form.get('avoid_overlap', 'true') == 'true'
            
            # Physics parameters
            gravity = int(request.form.get('gravity_strength', -8000))
            spring_length = int(request.form.get('spring_length', 95))
            central_gravity = float(request.form.get('central_gravity', 0.3))
            damping = float(request.form.get('damping', 0.09))
            
            # Create enhanced network visualization with search functionality
            net, graph, search_script, node_list = create_enhanced_network_with_search(
                filepath, template=template, layout=layout,
                hub_count=hub_count, width=width, height=height,
                node_shape=node_shape, node_size_multiplier=node_size,
                edge_width=edge_width, edge_type=edge_type,
                show_labels=show_labels, label_size=label_size,
                physics_enabled=physics_enabled, static_layout=static_layout,
                avoid_overlap=avoid_overlap,
                gravity_strength=gravity, spring_length=spring_length,
                central_gravity=central_gravity, damping=damping
            )
            
            # Save HTML output with search functionality
            output_filename = f"{file_id}_network.html"
            output_path = os.path.join(app.config['OUTPUT_FOLDER'], output_filename)
            
            # Get the original HTML and inject search functionality
            net.write_html(output_path)
            
            # Inject the search script into the HTML
            with open(output_path, 'r', encoding='utf-8') as f:
                html_content = f.read()
            
            # Insert search functionality before closing body tag
            enhanced_html = html_content.replace('</body>', f'{search_script}</body>')
            
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(enhanced_html)
            
            # Store metadata for image generation
            metadata = {
                'template': template,
                'layout': layout,
                'hub_count': hub_count,
                'node_shape': node_shape,
                'node_size': node_size,
                'edge_width': edge_width,
                'edge_type': edge_type,
                'show_labels': show_labels,
                'label_size': label_size,
                'static_layout': static_layout,
                'avoid_overlap': avoid_overlap,
                'gravity_strength': gravity,
                'spring_length': spring_length,
                'central_gravity': central_gravity,
                'damping': damping,
                'original_sif': filepath
            }
            
            metadata_path = os.path.join(app.config['OUTPUT_FOLDER'], f"{file_id}_metadata.json")
            with open(metadata_path, 'w') as f:
                json.dump(metadata, f)
            
            # Get enhanced network statistics
            stats = {
                'nodes': graph.number_of_nodes(),
                'edges': graph.number_of_edges(),
                'density': round(nx.density(graph), 4),
                'components': nx.number_connected_components(graph),
                'avg_degree': round(sum(dict(graph.degree()).values()) / graph.number_of_nodes(), 2) if graph.number_of_nodes() > 0 else 0,
                'clustering': round(nx.average_clustering(graph), 4) if graph.number_of_nodes() > 0 else 0,
                'diameter': nx.diameter(graph) if nx.is_connected(graph) else 'N/A (disconnected)',
                'node_list': node_list[:20]  # First 20 nodes for quick search suggestions
            }
            
            return jsonify({
                'success': True,
                'file_id': file_id,
                'output_file': output_filename,
                'stats': stats
            })
            
        except Exception as e:
            return jsonify({'error': f'Error processing file: {str(e)}'}), 500
        
        finally:
            # Clean up uploaded file
            if os.path.exists(filepath):
                os.remove(filepath)
    
    return jsonify({'error': 'Invalid file type. Please upload a .sif or .txt file'}), 400


@app.route('/generate-image/<file_id>', methods=['POST'])
def generate_high_res_image(file_id):
    """Generate high-resolution PNG images from network HTML using simple canvas export"""
    try:
        data = request.get_json()
        width = data.get('width', 3840)
        height = data.get('height', 2160)
        resolution = data.get('resolution', '4K')
        
        # Check if HTML file exists
        html_filename = f"{file_id}_network.html"
        html_path = os.path.join(app.config['OUTPUT_FOLDER'], html_filename)
        
        if not os.path.exists(html_path):
            return jsonify({'error': 'Network file not found'}), 404
        
        # Return instructions for client-side screenshot
        return jsonify({
            'success': True,
            'message': f'Please use browser screenshot for {resolution} resolution',
            'html_url': f'/view/{file_id}',
            'suggested_resolution': f'{width}x{height}'
        })
        
    except Exception as e:
        return jsonify({'error': f'Error generating image: {str(e)}'}), 500


@app.route('/search-nodes/<file_id>')
def search_nodes(file_id):
    """API endpoint to search for nodes in the network"""
    try:
        query = request.args.get('q', '').lower()
        if not query:
            return jsonify([])
        
        metadata_path = os.path.join(app.config['OUTPUT_FOLDER'], f"{file_id}_metadata.json")
        if not os.path.exists(metadata_path):
            return jsonify([])
        
        return jsonify({
            'matches': [],
            'suggestions': []
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/view/<file_id>')
def view_network(file_id):
    """Display the generated network visualization"""
    output_filename = f"{file_id}_network.html"
    output_path = os.path.join(app.config['OUTPUT_FOLDER'], output_filename)
    
    if not os.path.exists(output_path):
        return "Network not found", 404
    
    return send_file(output_path)


@app.route('/download/<file_id>')
def download_network(file_id):
    """Download the generated network HTML file"""
    output_filename = f"{file_id}_network.html"
    output_path = os.path.join(app.config['OUTPUT_FOLDER'], output_filename)
    
    if not os.path.exists(output_path):
        return "Network not found", 404
    
    return send_file(output_path, as_attachment=True, download_name=f"network_{file_id}.html")


@app.route('/api/templates')
def get_templates():
    """API endpoint to get available templates"""
    return jsonify(NETWORK_TEMPLATES)


@app.route('/api/palettes')
def get_palettes():
    """API endpoint to get color palettes"""
    return jsonify(COLOR_PALETTES)


@app.route('/api/shapes')
def get_shapes():
    """API endpoint to get node shapes"""
    return jsonify(NODE_SHAPES)


@app.route('/api/edge-types')
def get_edge_types():
    """API endpoint to get edge types"""
    return jsonify(EDGE_TYPES)


@app.route('/')
def index():
    """Main page with enhanced file upload form"""
    return render_template('index.html', 
                         templates=NETWORK_TEMPLATES,
                         node_shapes=NODE_SHAPES,
                         edge_types=EDGE_TYPES,
                         color_palettes=COLOR_PALETTES)


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)