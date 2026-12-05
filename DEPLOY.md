# Deploy guide

## Every host needs these values in `.env` (or the host's environment screen)

    DEBUG=0
    SECRET_KEY=<long random text>      # python -c "import secrets;print(secrets.token_urlsafe(50))"
    ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
    SITE_URL=https://yourdomain.com    # used by sitemap.xml, robots.txt and email links
    BEHIND_PROXY=1                     # Nginx, Render, Railway; use 0 if nothing is in front

## A) VPS (Ubuntu + Nginx)

    sudo mkdir -p /srv/nile && cd /srv/nile        # upload the project here
    python3 -m venv venv && venv/bin/pip install -r requirements.txt
    cp .env.example .env && nano .env
    venv/bin/python manage.py migrate
    venv/bin/python manage.py collectstatic --noinput
    venv/bin/python manage.py createsuperuser
    sudo chown -R www-data /srv/nile
    sudo cp deploy/nile.service /etc/systemd/system/ && sudo systemctl enable --now nile
    sudo cp deploy/nginx.conf /etc/nginx/sites-enabled/nile && sudo nginx -s reload
    sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com

## B) cPanel (Setup Python App)

1. Create the app with Python 3.12, startup file `passenger_wsgi.py`, entry point `application`.
2. Upload the project into the app folder and create `.env` (use `BEHIND_PROXY=0`).
3. In the app's terminal: `pip install -r requirements.txt`, `python manage.py migrate`,
   `python manage.py collectstatic --noinput`, `python manage.py createsuperuser`.
4. Restart the app and turn on SSL for the domain.

## C) Docker, Render or Railway

Build with the `Dockerfile`. Attach a **persistent disk at `/data`**, otherwise the database
and uploaded pictures are lost on every redeploy.

    docker build -t nile .
    docker run -d -p 8000:8000 -v nile-data:/data --env-file .env nile

Keep `DATA_DIR` empty in that env file (the image already uses `/data`).

## Demo data or real data

* To see everything filled in: `python manage.py seed_demo` (only on an empty database).
* For the real business: do **not** run it. Run `migrate` and `createsuperuser`, then add
  cities, FAQs and policy pages (slugs `returns`, `terms`, `privacy`) in `/django-admin/`,
  and products, banners and settings in `/dashboard/`.

## After going live

* Check `/healthz`, `/robots.txt`, `/sitemap.xml`.
* Add the site to Google Search Console and paste the code in Dashboard > Site settings.
* Once HTTPS works well, raise `HSTS_SECONDS` to `31536000`.
* Back up `db.sqlite3` and the `media/` folder daily.
