#!/bin/sh
if ! command -v cloudflared >/dev/null; then echo "Install it first with:  brew install cloudflared"; exit 1; fi
echo "Look for the https://....trycloudflare.com address below. That is the link to send."
cloudflared tunnel --url http://localhost:8000
