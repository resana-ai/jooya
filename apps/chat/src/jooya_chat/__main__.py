"""Entrypoint for python -m jooya_chat."""

import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run("jooya_chat.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "9341")))
