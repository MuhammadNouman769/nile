# Nile Beverages & Foods

One Django site for two products, **AquaNile Water** and **Natural Honey**, with one admin dashboard.
For going live see **DEPLOY.md**.

## Run it on your computer

You need Python 3.12 or newer. Open a terminal in this folder.

Windows (Command Prompt):

    python -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt
    copy .env.example .env
    python manage.py migrate
    python manage.py seed_demo
    python manage.py runserver

Mac or Linux:

    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env
    python manage.py migrate
    python manage.py seed_demo
    python manage.py runserver

`seed_demo` prints the **admin password once**. Save it. To choose your own:
`python manage.py seed_demo --admin-password "your-strong-password"`.
It only works on an empty database.

| Page | Address |
|---|---|
| Website | http://127.0.0.1:8000/ |
| Reviews | http://127.0.0.1:8000/reviews/ |
| Dashboard | http://127.0.0.1:8000/dashboard/ |
| FAQs, policies, cities, plant stages | http://127.0.0.1:8000/django-admin/ |

## Tests

    python manage.py test tests

## Folders

    core/        settings and main URLs
    apps/        accounts, banners, catalog, dashboard, honey, orders,
                 pages, payments, subscribers, water
    templates/   all HTML (header and footer are in templates/includes/)
    static/      CSS, JavaScript, fonts, logos, bottle and jar drawings
    media/       uploaded images

`main.js` handles page effects and `navigation.js` handles animated page changes
and add to cart. CSS is split into base, water, honey, animations and dashboard.

## Live effects

- Honey pages: honey bees fly around the jar and the story header. They come close when the cursor is over the area.
- Water pages: moving waves, fish that swim away from the cursor, bubbles that burst on touch, and ripples when you hover a bottle.
- All of these switch off when the visitor's device asks for reduced motion. The code is in `static/js/main.js` (search `liveScenes`) and the styles are in `water.css` and `honey.css`.

## Reviews

- A customer writes a review on a product page. It is hidden until staff publish it
  in **Dashboard > Reviews**, where you can also reply, pin, hide or delete.
- The demo reviews are dummy data. Each one shows a **Sample** label, and none of them
  appear when `DEBUG=0`. Use **Delete all sample reviews** before launch.

## Staff access

The admin account sees everything. For other staff, turn on "Staff status" in
django-admin. Add them to the **Finance** group only if they may see money pages
and send email to subscribers.

## What the dashboard controls

* **Products**: price, cost, litres, minimum and maximum order, sell one by one on/off, tags, photos
* **Bundles**: add, edit and delete packs (name, number of bottles, pack price)
* **Inventory**: receive stock, damage, count correction, history, CSV
* **Sales analytics**: sales, gross margin, product views, customer types, expenses
* **Orders**: A4 bill and 80 mm receipt printing
* **Banners**: picture, button text, link, start and end date
* **Site settings**: logo, address, social accounts, ordering minimums, delivery fee, SEO

Website minimum and maximum rules apply to website orders. Staff phone orders can go outside them (stock still applies).
Repeat delivery (daily, weekly, monthly) is recorded on the order; it does not create future orders by itself.

## Before going live

1. Replace demo content: products, prices, photos, address, phone, social links, cities, FAQs, lab results.
2. Set `SHOW_SAMPLE_REVIEWS=0`, or use **Delete all sample reviews**.
3. Have the returns, terms and privacy drafts reviewed.
4. Start with a new empty database, so no demo orders or money entries remain.
5. Do not make `media/uploads/` public.

## Not included

* Online payment gateway (staff record payments by hand)
* Automatic SMS or WhatsApp
* Excel export (exports are CSV; bills use the browser's print to PDF)
