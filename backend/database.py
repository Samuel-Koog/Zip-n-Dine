from typing import Optional
from sqlmodel import SQLModel, Field, create_engine, Session
from sqlalchemy.pool import StaticPool

DATABASE_URL = "sqlite:///./travel.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

def create_db_and_tables():
    SQLModel.metadata.create_all(engine)

def get_session():
    with Session(engine) as session:
        yield session

class UserRating(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)
    business_id: str = Field(index=True)
    rating: float = Field(ge=1.0, le=5.0)

class UserFeatures(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(unique=True, index=True)
    review_count: Optional[int] = Field(default=0)
    avg_stars: Optional[float] = Field(default=3.0)
    useful: Optional[int] = Field(default=0)
    fans: Optional[int] = Field(default=0)
    friends_count: Optional[int] = Field(default=0)
    elite_count: Optional[int] = Field(default=0)

class BusinessFeatures(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    business_id: str = Field(unique=True, index=True)
    name: Optional[str] = Field(default=None)
    postal_code: Optional[str] = Field(default=None, index=True)
    city: Optional[str] = Field(default=None, index=True)
    state: Optional[str] = Field(default=None, index=True)
    categories: Optional[str] = Field(default=None)
    is_restaurant: bool = Field(default=False, index=True)

    stars: Optional[float] = Field(default=None)
    review_count: Optional[int] = Field(default=0)
    lat: Optional[float] = Field(default=None)
    long: Optional[float] = Field(default=None)
    price: Optional[int] = Field(default=-1)
    credit_card: Optional[int] = Field(default=-1)
    reservations: Optional[int] = Field(default=-1)
    wheelchair: Optional[int] = Field(default=-1)