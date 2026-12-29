from pydantic import BaseModel, EmailStr, Field, ConfigDict
from typing import Literal
USERNAME_PATTERN = r'^[A-Za-z0-9._-]{3,30}$'
PHONE_PATTERN = r'^\+?[0-9\s\-()]{7,20}$'
class StrictRequest(BaseModel):
    # Reject unexpected fields (e.g. injected 'role' in profile/settings payloads)
    model_config=ConfigDict(extra='forbid')
class RegisterIn(StrictRequest):
    name:str=Field(min_length=2,max_length=100); email:EmailStr; password:str=Field(min_length=8,max_length=128)
    username:str|None=Field(default=None,pattern=USERNAME_PATTERN)
    phone_number:str|None=Field(default=None,pattern=PHONE_PATTERN)
class LoginIn(StrictRequest): email:EmailStr; password:str
class UserOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:int; name:str; email:str; role:str; is_active:bool
    username:str|None=None; phone_number:str|None=None
    has_avatar:bool=False; avatar_url:str|None=None
class TokenOut(BaseModel): access_token:str; token_type:str='bearer'; user:UserOut
class AnalyzeIn(StrictRequest): text:str=Field(min_length=1,max_length=10000)
class BatchIn(StrictRequest): texts:list[str]=Field(min_length=1,max_length=500)
class ProfileUpdate(StrictRequest):
    name:str=Field(min_length=2,max_length=100)
    username:str|None=Field(default=None,pattern=USERNAME_PATTERN)
    phone_number:str|None=Field(default=None,pattern=PHONE_PATTERN)
class SettingsIn(StrictRequest): language:Literal['en','ar']; theme:Literal['light','dark']
class UserAdminUpdate(StrictRequest):
    role:Literal['admin','analyst']|None=None
    is_active:bool|None=None
    name:str|None=Field(default=None,min_length=2,max_length=100)
    username:str|None=Field(default=None,pattern=USERNAME_PATTERN)
    phone_number:str|None=Field(default=None,pattern=PHONE_PATTERN)

class PasswordChange(StrictRequest):
    current_password:str=Field(min_length=8,max_length=128)
    new_password:str=Field(min_length=8,max_length=128)
    confirm_password:str=Field(min_length=8,max_length=128)
class ModelRegister(StrictRequest): name:str=Field(min_length=2,max_length=150); version:str=Field(min_length=1,max_length=80); checkpoint:str=Field(min_length=1,max_length=255)

class AdminUserCreate(StrictRequest):
    name:str=Field(min_length=2,max_length=100)
    email:EmailStr
    password:str=Field(min_length=8,max_length=128)
    role:Literal['admin','analyst']='analyst'
    username:str|None=Field(default=None,pattern=USERNAME_PATTERN)
    phone_number:str|None=Field(default=None,pattern=PHONE_PATTERN)

class TrainingIn(StrictRequest):
    dataset_id:int=Field(gt=0)
    epochs:int=Field(default=3,ge=1,le=20)
    batch_size:int=Field(default=4,ge=1,le=32)
