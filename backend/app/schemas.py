from pydantic import BaseModel, EmailStr, Field, field_validator
import re

CATEGORIES = {"upper", "lower", "dress", "footwear", "accessory", "outerwear"}


class RegisterIn(BaseModel):
    email: str
    password: str = Field(min_length=10, max_length=128)
    display_name: str = Field(default="", max_length=120)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        v = v.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("invalid email")
        return v


class LoginIn(BaseModel):
    email: str
    password: str


class ProfileIn(BaseModel):
    display_name: str = Field(max_length=120)


class ConsentIn(BaseModel):
    enabled: bool






class RecIn(BaseModel):
    occasion: str
    season: str = ""
    colors: list[str] = []
    style: str = ""
    selected_item_ids: list[str] = []
    budget: float | None = None
    limit: int = Field(default=6, ge=1, le=12)




class TrackIn(BaseModel):
    path: str = Field(max_length=120)
    session_id: str = Field(min_length=8, max_length=64)


class DeleteIn(BaseModel):
    password: str = Field(max_length=128)
