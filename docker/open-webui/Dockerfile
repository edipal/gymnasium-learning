ARG OPEN_WEBUI_TAG=main
FROM ghcr.io/open-webui/open-webui:${OPEN_WEBUI_TAG}

# Pre-install Google GenAI SDK >=1.68.0 so the owndev google_gemini.py pipe
# supports Search Grounding + Native Function Calling while keeping
# ENABLE_PIP_INSTALL_FRONTMATTER_REQUIREMENTS=false.
RUN pip install --no-cache-dir --upgrade "google-genai>=1.68.0,<3"
