FROM python:3.11-slim
WORKDIR /app
COPY . .
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 SEATWEAVE_DB=/var/lib/seatweave/seats.sqlite
RUN mkdir -p /var/lib/seatweave
EXPOSE 22290
CMD ["python3", "-m", "seatweave", "serve", "--host", "0.0.0.0", "--port", "22290"]
