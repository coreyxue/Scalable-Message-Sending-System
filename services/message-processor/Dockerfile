FROM python:3.12-slim

WORKDIR /app

# Install dependencies
COPY services/message-processor/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy shared library and service code
COPY shared/ shared/
COPY services/message-processor/ services/message-processor/

# Make packages importable
RUN touch services/__init__.py

# Both /app (for shared.*) and the service dir (for flat imports) must be on the path
ENV PYTHONPATH=/app:/app/services/message-processor

CMD ["python", "services/message-processor/main.py"]
