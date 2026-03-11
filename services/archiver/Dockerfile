FROM python:3.12-slim

WORKDIR /app

# Install dependencies
COPY services/archiver/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy shared library and service code
COPY shared/ shared/
COPY services/archiver/ services/archiver/

# Both /app (for shared.*) and the service dir (for flat imports) must be on the path
ENV PYTHONPATH=/app:/app/services/archiver

CMD ["python", "services/archiver/main.py"]
