"""Entrypoint for python -m jooya_api."""

import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run("jooya_api.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "9340")))
