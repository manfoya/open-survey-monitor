from pydantic import BaseModel


class ModeDemo(BaseModel):
    active: bool


class SessionDemo(BaseModel):
    access_token: str
    token_type: str
