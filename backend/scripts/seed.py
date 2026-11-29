"""Seed a sample catalogue without overwriting admin-edited products."""
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import passwords
from app.db.models import Category, Coupon, Product, ProductImage, Review, User, Variant
from app.db.session import engine

groups = [
    ("clothing", "Clothing", "Everyday layers built for movement.", [
        ("Ridgeline Overshirt", 9800, "A textured cotton twill overshirt with two chest pockets and a relaxed fit."),
        ("Everyday Heavy Tee", 3800, "Heavyweight cotton jersey with a ribbed collar and a straight hem."),
        ("Canyon Quilt Vest", 8800, "A lightly insulated, quilted layer with a full zip and bound armholes."),
        ("Traverse Utility Pant", 9400, "A straight-leg utility trouser with reinforced patch pockets and woven stretch."),
        ("Drift Rain Shell", 13200, "A lightweight hooded shell with an adjustable hem and zipped hand pockets."),
    ]),
    ("footwear", "Footwear", "From pavement to the trailhead.", [
        ("Approach Trail Sneaker", 11200, "A grippy trail sneaker with a breathable upper and cushioned heel."),
        ("Chalk Court Low", 8200, "A low-profile court sneaker with a padded collar and rubber cupsole."),
        ("Ramble Hiker Boot", 14800, "A supportive lace-up boot with a lugged outsole and a padded ankle."),
        ("Circuit Daily Trainer", 10400, "A lightweight trainer with a resilient midsole for daily mileage."),
        ("Current Trail Sandal", 6200, "A quick-drying strap sandal with adjustable closures and a textured footbed."),
    ]),
    ("watches", "Watches", "Timepieces with a practical point of view.", [
        ("Meridian Field Watch", 14800, "A legible analog field watch with a durable woven strap and mineral crystal."),
        ("Station Steel Watch", 17600, "A brushed stainless steel watch with a linked bracelet and clear hour markers."),
        ("Quiet Hours Watch", 13400, "A slim analog watch with a clean dial and understated matte finish."),
        ("Sounder Dive Watch", 19800, "A dive-inspired watch with a high-contrast dial and textured rubber strap."),
        ("Sunline Leather Watch", 15400, "An analog watch with a soft leather strap and warm, easy-to-read dial."),
    ]),
    ("bags-backpacks", "Bags & Backpacks", "Carry what you need, wherever you go.", [
        ("Range Daypack", 8600, "A compact canvas daypack with padded shoulders and a sleeve for everyday essentials."),
        ("Market Carryall", 5800, "A structured canvas tote with wide handles and an internal slip pocket."),
        ("Switchback Commuter", 11800, "A commuter backpack with a divided main compartment and padded laptop sleeve."),
        ("Long Haul Duffel", 12800, "A soft-sided travel duffel with a wide opening and removable shoulder strap."),
        ("Pace Crossbody Sling", 4900, "A compact technical sling with a zipped main pocket and adjustable strap."),
    ]),
]
editions = [
    ("", "The original field edition."),
    (" II", "A second edition with tonal hardware and subtle finish details."),
    (" Workshop", "A workshop edition featuring understated utility details."),
    (" Transit", "A transit edition designed for a lighter everyday setup."),
    (" Camp", "A camp edition with a muted finish inspired by outdoor equipment."),
]
labels = {
    "clothing": ("XS", "S", "M", "L", "XL"),
    "footwear": ("US 6", "US 7", "US 8", "US 9", "US 10", "US 11", "US 12"),
    "watches": ("One size",),
    "bags-backpacks": ("One size",),
}
media_root = Path(__file__).resolve().parents[2] / "frontend" / "public"


def slugify(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def run(db):
    reviewer_email = "catalogue-reviewer@example.com"
    reviewer = db.scalar(select(User).where(User.email == reviewer_email))
    if reviewer is None:
        reviewer = User(email=reviewer_email, name="Sample reviewer", active=False,
                        password_hash=passwords.hash(secrets.token_urlsafe(32)))
        db.add(reviewer)
        db.flush()
    for index, (key, name, description, styles) in enumerate(groups):
        category = db.scalar(select(Category).where(Category.slug == key))
        if category is None:
            category = Category(slug=key, name=name, description=description,
                                image=f"/images/{key}-0.jpg", position=index)
            db.add(category)
            db.flush()
        for style_index, (title, base_price, details) in enumerate(styles):
            for edition_index, (suffix, edition) in enumerate(editions):
                name = title + suffix
                slug = slugify(name)
                if db.scalar(select(Product.id).where(Product.slug == slug)):
                    continue
                dated = datetime(2025, 5, 5, tzinfo=timezone.utc) + timedelta(
                    days=60 - edition_index * 8 - style_index * 3
                )
                price = base_price + edition_index * 250
                sale = price * 85 // 100 if (style_index + edition_index + index) % 5 == 2 else None
                image = f"/images/{key}-{style_index}.jpg"
                alternate = f"/images/{key}-{style_index}-detail.jpg"
                images = [ProductImage(path=image, alt=title, position=0)]
                if (media_root / alternate.lstrip("/")).exists():
                    images.append(ProductImage(path=alternate, alt=f"{title} detail", position=1))
                product = Product(category_id=category.id, slug=slug, name=name, created_at=dated,
                                  description=f"{details} {edition}", featured=style_index == edition_index == 0,
                                  images=images, variants=[
                                      Variant(sku=f"FF-{index+1}{style_index+1}{edition_index+1}-{i+1:02}",
                                              label=label, price=price, sale_price=sale,
                                              stock=(11 + index * 9 + style_index * 7 + edition_index * 13 + i * 5) % 37)
                                      for i, label in enumerate(labels[key])
                                  ])
                db.add(product)
                if style_index == edition_index == 0:
                    db.flush()
                    db.add(Review(
                        user_id=reviewer.id, product_id=product.id, rating=(5 if index % 2 == 0 else 4),
                        body=["The fabric has a nice weight and layers well over a tee.",
                              "Comfortable on longer walks and the tread feels steady.",
                              "The dial is easy to read and the strap sits comfortably.",
                              "It holds the essentials, with room left for a light layer."][index],
                        status="published",
                    ))
    if not db.scalar(select(Coupon.id).where(Coupon.code == "FIELD10")):
        db.add(Coupon(code="FIELD10", kind="percent", amount=10, minimum=3000, per_customer=1))
    db.commit()


if __name__ == "__main__":
    with Session(engine()) as session:
        run(session)
    print("Sample catalogue seeded.")

