FROM python:3.12-slim

WORKDIR /app

# Install dependencies
COPY services/notification-service/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy shared library and service code
COPY shared/ shared/
COPY services/notification-service/ services/notification-service/

# Both /app (for shared.*) and the service dir (for flat imports) must be on the path
ENV PYTHONPATH=/app:/app/services/notification-service

CMD ["python", "services/notification-service/main.py"]
