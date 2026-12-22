FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV BACKEND_URL=http://backend:8000

COPY requirements.txt requirements-tools.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-tools.txt

COPY backend ./backend
COPY migrations ./migrations
COPY tests ./tests
COPY tools ./tools
COPY frontend ./frontend

CMD ["python", "-m", "tools.cli", "idle"]
