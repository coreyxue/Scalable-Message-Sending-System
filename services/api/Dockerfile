FROM python:3.12-slim

WORKDIR /app

# Install dependencies
COPY services/api/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy shared library and service code
COPY shared/ shared/
COPY services/api/ services/api/

# Make packages importable
RUN touch services/__init__.py

ENV PYTHONPATH=/app

EXPOSE 8000
CMD ["uvicorn", "services.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
