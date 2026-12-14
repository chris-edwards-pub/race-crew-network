FROM python:3.13-slim

WORKDIR /app

RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
    default-libmysqlclient-dev gcc pkg-config \
    libpango-1.0-0 libpangocairo-1.0-0 libgdk-pixbuf-2.0-0 \
    libffi-dev libcairo2 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
# Uninstall pip after installing deps: it is not used at runtime, and its vendored
# copies of certifi/urllib3/msgpack/setuptools keep tripping the Trivy scan.
RUN pip install --no-cache-dir -r requirements.txt \
    && pip uninstall -y pip \
    && apt-get purge -y linux-libc-dev \
    && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/*

# Unprivileged user for running the app (not active yet: see the USER note below).
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /home/app --create-home \
       --shell /usr/sbin/nologin app

COPY . .

# Code stays root-owned and read-only to the app user. The build context can carry
# owner-only modes (e.g. 700 from a synced folder), so normalise them; only
# uploads/ is writable.
RUN chmod -R a+rX,go-w /app \
    && chmod 755 /app/entrypoint.sh \
    && mkdir -p /app/uploads \
    && chown app:app /app/uploads \
    && chmod 750 /app/uploads

# TODO: switch to `USER app` once Lightsail accepts the non-root image. v0.81.6 and
# v0.81.7 ran as app and both deploys failed Lightsail's health check ("Took too
# long") with no app errors, so the image runs as root again for now. The user,
# permissions and uploads ownership above are kept so re-enabling is one line.

EXPOSE 8000

CMD ["./entrypoint.sh"]
