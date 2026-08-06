import enum
from typing import Optional
from pydantic import BaseModel, EmailStr, ConfigDict

class UserRoleEnum(str, enum.Enum):
    PARTNER = "partner"
    ARTICLE = "article"
    STAFF = "staff"
    FIRM_ADMIN = "firm_admin"
    CLIENT = "client"

class UserRegister(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    firm_name: str
    role: UserRoleEnum = UserRoleEnum.PARTNER

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: str
    email: EmailStr
    full_name: Optional[str]
    firm_id: str
    role: str

    model_config = ConfigDict(from_attributes=True)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

class TokenPayload(BaseModel):
    sub: str          # user_id
    firm_id: str
    role: str
    email: str
