FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PRICING_REVIEW_DB=/var/lib/pricing/portfolio_reviews.sqlite3 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app
COPY . .
RUN python -m pip install --no-cache-dir -r requirements-dashboard.txt \
    && python -m pip check \
    && groupadd --gid 10001 pricing \
    && useradd --uid 10001 --gid pricing --no-create-home pricing \
    && install -d -o pricing -g pricing -m 0700 /var/lib/pricing

RUN chmod -R a+rX /app

USER 10001:10001
EXPOSE 8501
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8501/_stcore/health', timeout=2).read()"]
CMD ["python", "-m", "streamlit", "run", "dashboard.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
