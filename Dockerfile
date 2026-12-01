FROM python:3.13-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

# Standard library only: nothing to install.
COPY cassiopeia ./cassiopeia

ENTRYPOINT ["python", "-m", "cassiopeia"]
CMD ["run"]
