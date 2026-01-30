# Interactive Network Visualization (Flask + PyVis)

A Flask web application to upload SIF network files and generate interactive, stylable visualizations with search, subnetwork isolation, and high-res export helpers.

## Features
- Upload .sif or .txt network files
- Themed templates, node shapes, edge styles, labels
- Improved overlap-avoidant layouts
- Search and highlight nodes + neighbors
- Subnetwork isolation and SIF export
- Client-side high-res PNG export helpers

## Requirements
- Python 3.9+
- pip packages:
  - flask, networkx, pyvis, pillow
  - Optional: pyppeteer (for server-side render, not required)

## Setup
1. Create and activate a virtual environment (recommended).
2. Install dependencies:
   - pip install -r requirements.txt
   - If requirements.txt is missing: pip install flask networkx pyvis pillow
3. Ensure folders exist (created automatically): uploads/, static/outputs/

## Run
- Windows PowerShell:
  - python app.py
- App runs on http://localhost:5000
- Open the page and upload your SIF file.

## Project Structure
- app.py: Flask app and visualization logic
- templates/index.html: Upload UI
- static/outputs/: Generated HTML + metadata
- lib/: Bundled client libraries (vis-network, tom-select)

## Notes
- High-res PNG export is performed client-side via canvas.
- Server-side PNG via pyppeteer is optional and disabled by default.
- Uploaded files are cleaned up after processing; outputs are kept in static/outputs.

## Git
- Initialize and push:
  - git init
  - git add .
  - git commit -m "Initial commit"
  - git remote add origin <your-repo-url>
  - git push -u origin main

## License
Specify your license (e.g., MIT) before publishing.