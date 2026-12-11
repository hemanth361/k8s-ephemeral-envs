# The in-cluster test runner that `helm test` starts as a Pod inside the PR namespace.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir pytest==8.3.* httpx==0.27.* \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin runner
WORKDIR /suite
COPY *.py /suite/incluster/
USER 10001
CMD ["python", "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", "incluster"]
