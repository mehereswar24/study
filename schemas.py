from pydantic import BaseModel, EmailStr
from typing import Optional, List, Dict, Any
from datetime import datetime

# --- Token Schemas ---
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: Optional[str] = None

# --- User Schemas ---
class UserBase(BaseModel):
    email: EmailStr
    full_name: Optional[str] = None

class UserCreate(UserBase):
    password: str

class UserResponse(UserBase):
    id: int
    created_at: datetime
    
    class Config:
        from_attributes = True

# --- Study Material Schemas ---
class StudyMaterialBase(BaseModel):
    type: str
    content: Dict[str, Any]

class StudyMaterialCreate(StudyMaterialBase):
    pass

class StudyMaterialResponse(StudyMaterialBase):
    id: int
    document_id: int
    created_at: datetime
    
    class Config:
        from_attributes = True

# --- Document Schemas ---
class DocumentBase(BaseModel):
    title: str

class DocumentCreate(DocumentBase):
    raw_text: str

class DocumentResponse(DocumentBase):
    id: int
    user_id: int
    upload_time: datetime
    materials: List[StudyMaterialResponse] = []
    
    class Config:
        from_attributes = True
