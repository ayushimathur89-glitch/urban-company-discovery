import os, json, hashlib, secrets
from datetime import datetime, date
from typing import Optional
from fastapi import FastAPI, Header, HTTPException, Depends
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Column, String, Date, DateTime, Text, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from openai import OpenAI

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./homecare.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

class Profile(Base):
    __tablename__ = "profiles"
    owner = Column(String(64), primary_key=True)
    home_type = Column(String(80), default="")
    rooms = Column(String(80), default="")
    appliances = Column(Text, default="[]")
    preferences = Column(Text, default="")
    updated_at = Column(DateTime, default=datetime.utcnow)

class Service(Base):
    __tablename__ = "services"
    id = Column(String(36), primary_key=True)
    owner = Column(String(64), index=True, nullable=False)
    category = Column(String(80), nullable=False)
    service_date = Column(String(40), default="")
    description = Column(Text, default="")
    provider_note = Column(Text, default="")
    warranty_note = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)

class Reminder(Base):
    __tablename__ = "reminders"
    id = Column(String(36), primary_key=True)
    owner = Column(String(64), index=True, nullable=False)
    title = Column(String(180), nullable=False)
    due_date = Column(String(20), default="")
    reason = Column(Text, default="")
    status = Column(String(20), default="planned")

Base.metadata.create_all(bind=engine)
app = FastAPI(title="HomeCare Companion", version="1.0.0")
app.mount("/static", StaticFiles(directory="static"), name="static")

def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

def owner_from_token(authorization: Optional[str] = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Your private browser key is missing. Refresh and try again.")
    token = authorization[7:].strip()
    if len(token) < 40:
        raise HTTPException(401, "Invalid browser key.")
    return hashlib.sha256(token.encode()).hexdigest()

class ProfileIn(BaseModel):
    home_type: str = Field(default="", max_length=80)
    rooms: str = Field(default="", max_length=80)
    appliances: list[str] = Field(default_factory=list)
    preferences: str = Field(default="", max_length=1000)

class ServiceIn(BaseModel):
    category: str = Field(min_length=1, max_length=80)
    service_date: str = Field(default="", max_length=40)
    description: str = Field(default="", max_length=3000)
    provider_note: str = Field(default="", max_length=1000)
    warranty_note: str = Field(default="", max_length=1000)

class ReminderIn(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    due_date: str = Field(default="", max_length=20)
    reason: str = Field(default="", max_length=1000)

def service_dict(s):
    return {"id":s.id,"category":s.category,"service_date":s.service_date,"description":s.description,"provider_note":s.provider_note,"warranty_note":s.warranty_note}

def ai_json(system, payload):
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise HTTPException(503, "AI is not configured yet. Add OPENAI_API_KEY in the deployment environment.")
    try:
        client = OpenAI(api_key=key)
        response = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL","gpt-4o-mini"),
            temperature=0.2,
            response_format={"type":"json_object"},
            messages=[{"role":"system","content":system},{"role":"user","content":json.dumps(payload)}]
        )
        return json.loads(response.choices[0].message.content)
    except HTTPException: raise
    except Exception as e:
        raise HTTPException(502, "The AI service could not complete this request. Please try again.")

@app.get("/health")
def health(): return {"status":"ok","service":"homecare-companion"}

@app.get("/", response_class=HTMLResponse)
def home():
    with open("static/index.html", encoding="utf-8") as f: return f.read()

@app.get("/api/profile")
def get_profile(owner=Depends(owner_from_token), db:Session=Depends(get_db)):
    p=db.get(Profile,owner)
    if not p: return {"home_type":"","rooms":"","appliances":[],"preferences":""}
    return {"home_type":p.home_type,"rooms":p.rooms,"appliances":json.loads(p.appliances or "[]"),"preferences":p.preferences}

@app.put("/api/profile")
def save_profile(data:ProfileIn, owner=Depends(owner_from_token), db:Session=Depends(get_db)):
    p=db.get(Profile,owner) or Profile(owner=owner)
    p.home_type=data.home_type; p.rooms=data.rooms; p.appliances=json.dumps(data.appliances); p.preferences=data.preferences; p.updated_at=datetime.utcnow()
    db.add(p); db.commit()
    return {"ok":True}

@app.get("/api/services")
def list_services(owner=Depends(owner_from_token), db:Session=Depends(get_db)):
    return [service_dict(s) for s in db.query(Service).filter_by(owner=owner).order_by(Service.created_at.desc()).all()]

@app.post("/api/services")
def add_service(data:ServiceIn, owner=Depends(owner_from_token), db:Session=Depends(get_db)):
    s=Service(id=secrets.token_hex(16),owner=owner,**data.model_dump())
    db.add(s); db.commit()
    return service_dict(s)

@app.delete("/api/services/{service_id}")
def delete_service(service_id:str, owner=Depends(owner_from_token), db:Session=Depends(get_db)):
    s=db.query(Service).filter_by(id=service_id,owner=owner).first()
    if not s: raise HTTPException(404,"Service record not found.")
    db.delete(s); db.commit(); return {"ok":True}

@app.post("/api/ai/interpret")
def interpret(data:dict, owner=Depends(owner_from_token)):
    return ai_json(
      "Turn the customer's note into a structured home service record. Never invent dates, providers, parts, warranty, or work. Use empty strings for unknown values. Choose category from: Cleaning, AC servicing, Plumbing, Electrical, Appliance repair, Pest control, Painting, Salon & beauty, Other. Return JSON with category, service_date, description, provider_note, warranty_note, missing_information (array).",
      {"note":str(data.get("note",""))[:3000]}
    )

@app.post("/api/ai/plan")
def plan(owner=Depends(owner_from_token), db:Session=Depends(get_db)):
    p=db.get(Profile,owner)
    services=[service_dict(s) for s in db.query(Service).filter_by(owner=owner).all()]
    if not services and not p:
        raise HTTPException(400,"Add your home profile or at least one service record first.")
    context={"profile":{"home_type":p.home_type if p else "", "rooms":p.rooms if p else "", "appliances":json.loads(p.appliances or "[]") if p else [],"preferences":p.preferences if p else ""},"services":services}
    result=ai_json(
      "You are a cautious home maintenance planning assistant. Suggest only general, non-urgent, customer-controlled tasks relevant to the supplied home profile and service history. Never claim an appliance is faulty or a task is due unless the input supports it. Do not invent manufacturer intervals. If timing is uncertain, say so and suggest checking the manufacturer's manual or a qualified professional. Do not create more than 5 suggestions. Do not recommend unsafe DIY, electrical, gas, structural, chemical or ladder work. Return JSON: {intro:string, suggestions:[{title:string,category:string,priority:'Low'|'Medium'|'High',timing:string,reason:string,confidence:'Based on your records'|'General suggestion'|'Needs confirmation',checklist:[string]}]}.",
      context)
    return result

@app.post("/api/ai/brief")
def brief(data:dict, owner=Depends(owner_from_token)):
    result=ai_json(
      "Create a concise service brief for the customer to share with any service provider. Use only provided details. Do not book, contact anyone, quote prices, or imply Urban Company affiliation. Return JSON with title, requirement, previous_work, questions_to_ask (array), information_to_confirm (array).",
      {"need":str(data.get("need",""))[:2000],"history":data.get("history",[])}
    )
    return result

@app.get("/api/reminders")
def list_reminders(owner=Depends(owner_from_token),db:Session=Depends(get_db)):
    return [{"id":r.id,"title":r.title,"due_date":r.due_date,"reason":r.reason,"status":r.status} for r in db.query(Reminder).filter_by(owner=owner).all()]

@app.post("/api/reminders")
def add_reminder(data:ReminderIn,owner=Depends(owner_from_token),db:Session=Depends(get_db)):
    r=Reminder(id=secrets.token_hex(16),owner=owner,**data.model_dump())
    db.add(r);db.commit()
    return {"id":r.id,"title":r.title,"due_date":r.due_date,"reason":r.reason,"status":r.status}

@app.patch("/api/reminders/{reminder_id}")
def complete_reminder(reminder_id:str,owner=Depends(owner_from_token),db:Session=Depends(get_db)):
    r=db.query(Reminder).filter_by(id=reminder_id,owner=owner).first()
    if not r: raise HTTPException(404,"Reminder not found.")
    r.status="done";db.commit();return {"ok":True}

@app.delete("/api/data")
def delete_all(owner=Depends(owner_from_token),db:Session=Depends(get_db)):
    db.query(Service).filter_by(owner=owner).delete()
    db.query(Reminder).filter_by(owner=owner).delete()
    db.query(Profile).filter_by(owner=owner).delete()
    db.commit();return {"ok":True}
