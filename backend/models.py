import json
from sqlalchemy import Column, Integer, String, Float, DateTime, Text, Boolean
from sqlalchemy.types import TypeDecorator, TEXT
from sqlalchemy.sql import func
from database import Base


class JSONList(TypeDecorator):
    """Stores a Python list as JSON text, compatible with SQLite."""
    impl = TEXT
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return "[]"
        return json.dumps(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return []
        try:
            return json.loads(value)
        except Exception:
            return []


class Listing(Base):
    __tablename__ = "listings"

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String(50), index=True)           # craigslist, streeteasy, etc.
    external_id = Column(String(200), unique=True, index=True)
    url = Column(String(1000))
    title = Column(String(500))
    price = Column(Integer, nullable=True)            # monthly rent USD
    bedrooms = Column(Float, nullable=True)           # 0 = studio, 1, 1.5, 2
    bathrooms = Column(Float, nullable=True)
    sqft = Column(Integer, nullable=True)
    address = Column(String(300), nullable=True)
    neighborhood = Column(String(100), nullable=True)
    borough = Column(String(50), nullable=True)
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    distance_miles = Column(Float, nullable=True)     # from 255 E 55th St
    transit_time_walk = Column(Integer, nullable=True)    # minutes walking
    transit_time_transit = Column(Integer, nullable=True) # minutes by subway/bus
    available_date = Column(String(100), nullable=True)
    images = Column(JSONList, default=list)
    description = Column(Text, nullable=True)
    amenities = Column(JSONList, default=list)
    pets_allowed = Column(Boolean, nullable=True)
    laundry = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
