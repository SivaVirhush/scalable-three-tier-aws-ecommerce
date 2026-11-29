from fastapi import APIRouter
from sqlalchemy import select

from app.core.query import require
from app.core.schemas import AddressIn, AddressOut, ProfileUpdate, UserOut
from app.core.security import Customer
from app.db.models import Address
from app.db.session import DB

router = APIRouter(prefix="/users/me", tags=["Users"])


@router.get("", response_model=UserOut)
def get_profile(user: Customer):
    return user


@router.patch("", response_model=UserOut)
def update_profile(data: ProfileUpdate, db: DB, user: Customer):
    user.name = data.name
    db.commit()
    return user


@router.get("/addresses", response_model=list[AddressOut])
def addresses(db: DB, user: Customer):
    return db.scalars(select(Address).where(Address.user_id == user.id).order_by(Address.id)).all()


@router.post("/addresses", response_model=AddressOut, status_code=201)
def create_address(data: AddressIn, db: DB, user: Customer):
    address = Address(user_id=user.id, **data.model_dump())
    db.add(address)
    db.commit()
    return address


def own_address(db, user_id, address_id):
    query = select(Address).where(Address.id == address_id, Address.user_id == user_id)
    return require(db.scalar(query), "Address")


@router.patch("/addresses/{address_id}", response_model=AddressOut)
def update_address(address_id: int, data: AddressIn, db: DB, user: Customer):
    address = own_address(db, user.id, address_id)
    for key, value in data.model_dump().items():
        setattr(address, key, value)
    db.commit()
    return address


@router.delete("/addresses/{address_id}", status_code=204)
def delete_address(address_id: int, db: DB, user: Customer):
    db.delete(own_address(db, user.id, address_id))
    db.commit()

