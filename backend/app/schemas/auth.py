from pydantic import BaseModel, Field


# User Registration
class UserRegister(BaseModel):
    username: str = Field(min_length=3, max_length=100)
    email: str = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=150)


# User Login
class UserLogin(BaseModel):
    username: str
    password: str


# Authentication Response
class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"