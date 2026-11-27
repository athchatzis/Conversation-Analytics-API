import os.path
import shutil
import tempfile

import fastapi
from fastapi import FastAPI, UploadFile

from models import SupportMessage,MessageRepository,AnalyticsService,TwitterCsvReader,MessageImportService
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from fastapi import Query

db_path = Path(__file__).resolve().with_name("demo_messages.db")
repository = MessageRepository(db_path)
analytics = AnalyticsService(repository)
upload_dir = "uploads"
os.makedirs(upload_dir,exist_ok=True)
@asynccontextmanager
async def lifespan(app: FastAPI):
    repository.initialize()
    yield

app = FastAPI(title="Conversation Analytics API", lifespan=lifespan)
@app.get("/health")
def health() -> dict[str,str]:
    return {"status":"ok"}
@app.get("/messages/{message_id}")
def get_message(message_id: str) -> SupportMessage:
    message = repository.get(message_id)
    if message is None:
        raise fastapi.HTTPException(status_code=404,detail="Message Not Found!")
    return message

@app.get("/messages")
def list_messages(
    role: Literal["customer", "agent"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[SupportMessage]:
    return repository.get_recent(role=role,limit=limit,offset=offset)

#GET /analytics/summary
@app.get("/analytics/summary")
def analytics_summary() -> dict:
    df = analytics.load_dataframe()
    return analytics.summary(df)

#GET /analytics/daily-volume
@app.get("/analytics/daily-volume")
def daily_volume()->list[dict]:
    #df must be loaded every time when endpoint is called cause CSV data maybe changed since last save
    df = analytics.load_dataframe()
    return analytics.daily_volume(df)

#GET /analytics/response-summary
@app.get("/analytics/response-summary")
def response_summary()->dict:
    #df must be loaded every time when endpoint is called cause CSV data maybe changed since last save
    df = analytics.load_dataframe()
    return analytics.response_summary(df)

@app.post("/imports/csv")
async def import_messages(file: UploadFile) -> dict:
    #Είναι post, αρα ΕΓΩ δέχομαι δεδομένα απο το fastAPI(upload file) και φτιάχνω μια λογική
    # το Chat ζητάει να: κάνω ενα temp folder όπου μέσα σε αυτό θα μπεί ένα copy του sample.csv
    # Το Fastapi και πιο συγκεκριμένα το Uploadfile module τού, δέν έχει την ίδια λειτουργία με το Path().
    # Το Uploadfile δεν μπορεί να επεξεργαστεί αρχεία μέσω του Path που του δίνουμε, αλλά δημιουργεί δικά του προσωρινά copies-
    #-στον δίσκο και απο εκεί κάνει τις απαραίτητες ενέργειες.
    data ={}
    if not (file.filename or "").lower().endswith(".csv"):
        raise fastapi.HTTPException(status_code=400, detail="Expected a CSV file")

    with tempfile.TemporaryDirectory() as temp_dir:
        #creating temp directory
        temp_file_path = os.path.join(temp_dir,file.filename)
        temp_p = Path(temp_dir) / file.filename
        print(f"Temp path created! File Path: {temp_file_path}")

        #Coping the data from .csv file into the temp file
        with open(temp_file_path , "wb") as temp_file:
            shutil.copyfileobj(file.file,temp_file)

        reader = TwitterCsvReader(Path(temp_file_path))
        import_service = MessageImportService(repository)
        try:
            return import_service.import_csv(reader)
        except ValueError as exc:
            raise fastapi.HTTPException(status_code=400, detail=str(exc)) from exc