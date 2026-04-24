#!/bin/bash
if [ "$DEV" = "true" ]; then
    exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --reload
else
    exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
fi
