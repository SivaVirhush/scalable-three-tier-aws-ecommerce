from datetime import datetime
from typing import Annotated, Literal

from fastapi import Query
from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, StringConstraints, field_validator, model_validator

from app.core.config import settings

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Slug = Annotated[str, StringConstraints(min_length=1, max_length=120, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40, pattern=r"^[A-Za-z0-9-]+$")]
Quantity = Annotated[int, Field(ge=1, le=99)]
Money = Annotated[int, Field(ge=0, le=10_000_000)]
PositiveMoney = Annotated[int, Field(gt=0, le=10_000_000)]
Page = Annotated[int, Query(ge=1, le=100_000)]
Limit = Annotated[int, Query(ge=1, le=100)]
OrderState = Literal["confirmed", "processing", "shipped", "delivered", "cancelled"]
ReviewState = Literal["pending", "published", "rejected"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PageResult[T](BaseModel):
    items: list[T]
    total: int
    page: int
    limit: int


class UserOut(ORM):
    id: int
    email: EmailStr
    name: str
    role: Literal["customer", "admin"]
    active: bool
    created_at: datetime


class Register(BaseModel):
    name: Name
    email: EmailStr
    password: Annotated[str, Field(min_length=12, max_length=128)]


class Login(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(min_length=1, max_length=128)]


class SessionOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


class ProfileUpdate(BaseModel):
    name: Name


class AddressIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    recipient: Name
    line1: str = Field(min_length=1, max_length=180)
    line2: str = Field(default="", max_length=180)
    city: str = Field(min_length=1, max_length=100)
    region: str = Field(min_length=1, max_length=100)
    postal_code: str = Field(min_length=1, max_length=24)
    country: str = Field(pattern=r"^[A-Za-z]{2}$")

    @field_validator("country")
    @classmethod
    def uppercase(cls, value):
        return value.upper()


class AddressOut(AddressIn, ORM):
    id: int


def asset_path(value: str) -> str:
    if value.startswith("/images/") and not any(segment in ("", ".", "..") for segment in value[8:].split("/")):
        if all(char.isalnum() or char in "/-._" for char in value):
            return value
    if value.startswith("https://"):
        return str(HttpUrl(value))
    raise ValueError("Use an HTTPS image URL or a local path under /images/.")


def delivery_url(value: str) -> str:
    if value.startswith("/images/") and settings().image_base_url:
        return settings().image_base_url.rstrip("/") + value
    return value


class CategoryOut(ORM):
    id: int
    name: str
    slug: str
    description: str
    image: str
    position: int


class CategoryIn(BaseModel):
    description: str = Field(max_length=1000)
    image: str = Field(max_length=600)
    position: int = Field(ge=0, le=1000)

    @field_validator("image")
    @classmethod
    def validate_asset(cls, value):
        return asset_path(value) if value else value


class ImageIn(BaseModel):
    path: str = Field(max_length=600)
    alt: str = Field(default="", max_length=150)
    position: int = Field(default=0, ge=0, le=1000)

    _asset = field_validator("path")(asset_path)


class ImageOut(ImageIn, ORM):
    id: int


class VariantIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    sku: str = Field(min_length=1, max_length=80)
    label: str = Field(min_length=1, max_length=100)
    price: PositiveMoney
    sale_price: PositiveMoney | None = None
    active: bool = True

    @model_validator(mode="after")
    def validate_sale(self):
        if self.sale_price is not None and self.sale_price >= self.price:
            raise ValueError("Sale price must be lower than the regular price.")
        return self


class VariantCreate(VariantIn):
    stock: int = Field(default=0, ge=0, le=1_000_000)


class VariantOut(VariantIn, ORM):
    id: int
    stock: int
    effective_price: int


class ProductIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=150)
    slug: Slug
    category_id: int = Field(gt=0)
    description: str = Field(min_length=1, max_length=6000)
    active: bool = True
    featured: bool = False
    images: list[ImageIn] = Field(default_factory=list, max_length=12)


class ProductCreate(ProductIn):
    variants: list[VariantCreate] = Field(min_length=1, max_length=30)


class ProductOut(ORM):
    id: int
    name: str
    slug: str
    description: str
    category: CategoryOut
    images: list[ImageOut]
    variants: list[VariantOut]
    active: bool
    featured: bool
    created_at: datetime
    rating: float = 0
    review_count: int = 0
    popularity: int = 0
    currency: str
    price: int | None = None
    list_price: int | None = None
    in_stock: bool = False

