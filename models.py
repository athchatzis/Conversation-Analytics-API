import sqlite3
import pandas as pd
from cryptography.hazmat.asn1 import Null

from pydantic import BaseModel, field_validator,AwareDatetime, ValidationInfo
from datetime import datetime, UTC

import csv
from pathlib import Path
from collections.abc import Iterator



class SupportMessage(BaseModel):
    """SupportMessage κλάση, αποτελεί ενα twitter Support message το οποίο χρησιμοποιεί ενα καινούργιο μοντέλο για validation
     Το μοντέλο λέγεται pydantic και είναι ένα Validation Model που μσς επιτρέπει advanced μεθόδους για να κάνουμε validate
     τα fields/attributes της κλάσης--> Συνήθως ονομάζονται fields στην pydantic!"""
    message_id : str
    author_id : str
    role : str
    created_at : AwareDatetime
    text : str
    in_reply_to_id : str | None = None

    #Εδώ το field_validator είναι decorator και αναλαμβάνει να θέσει κάποιο validation στο field που θέλουμε
    #εδω κάνουμε στο field = role
    @field_validator("role")
    @classmethod
    def validate_role(cls,new_role):
        if new_role not in ("customer","agent"):
            raise ValueError ("Role must be either 'customer' or 'agent'")
        return new_role

    #Πολλαπλό Validation σε περισσότερα του ενος field. Εδω τα 3 field θέλουμε να έχουν το ίδιο validation
    #αρα δεν χρειάζεται να κάνουμε 3 διαφορετικά @field_validation. Εδώ γίνεται validate ενα-μετά το άλλο.
    @field_validator("message_id", "author_id", "text")
    @classmethod
    def validate_required_text(cls, new_value:str, info : ValidationInfo) -> str:
        new_value = new_value.strip()
        if not new_value:
            raise ValueError(f"Field: {info.field_name}, can not be empty!")
        return new_value


    @field_validator("in_reply_to_id")
    @classmethod
    def validate_in_reply_to_id(cls,rep_id: str | None, info: ValidationInfo):
        if rep_id is None:
            return None
        rep_id = rep_id.strip()
        if not rep_id:
            raise ValueError("Field: 'in_reply_to_id', cannot be empty")
        if rep_id == info.data.get("message_id"):
            raise ValueError("Field: 'in_reply_to_id' cannot be the same as Field: 'message_id'")
        return rep_id

    @field_validator("created_at")
    @classmethod
    def validate_created_at(cls,value:datetime):
        return value.astimezone(UTC)

class TwitterCsvReader:
    #διαβάζει δεδομένα από CSV και μετατρέπει κάθε εγγραφή σε ένα έγκυρο SupportMessage
    #Ορισμένα πεδία του csv δεν αντιστοιχούν σε fields που θέσαμε στο SupportMessage
    #Μετατρέπει επιπλέον τα true/false τιμές του πεδίου inbound του csv σε 'customer' και 'agend'
    def __init__(self, file_path: Path):
        self.file_path = file_path

    def iter_rows(self) -> Iterator[dict[str, str]]:
        """Το iter_row επιστρέφει μια-μια την κάθε εγγραφή dict. Αυτό είναι ωφέλιμο οταν έχουμε μεγάλου Όγκου δεδομένων"""
        with open(self.file_path , "r", encoding="utf-8", newline="") as f:
            csv_reader = csv.DictReader(f)
            if csv_reader.fieldnames is None:
                raise ValueError("CSV file is empty or has no headers.")
            header = csv_reader.fieldnames
            expected_keys = ["tweet_id", "author_id", "inbound", "created_at", "text", "in_response_to_tweet_id"]
            for key in expected_keys:
                if key not in header:
                    raise ValueError(f"Key {key} is missing")
            for row in csv_reader:
                yield row

    def parse_created_at(self, value: str) -> datetime:
        """Μορφοποιηθεί και επιστρέφει το date στο απαιτούμενο datetime"""
        return datetime.strptime(value,"%a %b %d %H:%M:%S %z %Y")

    def parse_row(self, row: dict[str, str]) -> SupportMessage:
        """Λαμβάνει το dict, αλλάζει οτι κλειδια χρειάζεται και παράγει ενα SupportMessage object μέσω των νέων δεδομένων"""
        format_value = row["inbound"].strip().lower()
        if format_value not in ("true","false"):
            raise ValueError("Role values can only be true or false")
        format_date = self.parse_created_at(row["created_at"])  # Date parser OK
        role = "customer" if format_value =="true" else "agent" # Role is OK
        in_reply_to_id = None if not row["in_response_to_tweet_id"].strip() else row["in_response_to_tweet_id"]
        data_send = {
            "message_id" : row["tweet_id"],
            "author_id" : row["author_id"],
            "role" : role,
            "created_at" : format_date,
            "text" : row["text"],
            "in_reply_to_id" : in_reply_to_id
        }
        return SupportMessage.model_validate(data_send)


class MessageRepository:
    #η κλάση που επικοινωνεί με τη βάση SQL
    def __init__(self,db_path):
        self.db_path = db_path

    def initialize(self) -> None:
        """Η initialize() δημιουργεί, αν χρειάζεται, έναν πίνακα messages με πεδία:
        message_id, author_id, role, created_at, text, in_reply_to_id"""
        connection = None
        try:
            connection = sqlite3.connect(self.db_path)
            cursor = connection.cursor()
            cursor.execute("""CREATE TABLE IF NOT EXISTS message (message_id TEXT PRIMARY KEY NOT NULL, author_id TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('customer', 'agent')), created_at TEXT NOT NULL, text TEXT NOT NULL, in_reply_to_id TEXT)""")
        except sqlite3.Error as e:
            print(e)
            raise
        finally:
            if connection is not None:
                connection.close()

    def add(self, message: SupportMessage) -> bool:
        """Η add(message) αποθηκεύει ένα έγκυρο SupportMessage στο db.
        Επιστρέφει True όταν αποθηκεύτηκε νέα εγγραφή.
        Επιστρέφει False όταν υπάρχει ήδη το ίδιο message_id.
        Σε υπάρχον ID διατηρεί την αρχική εγγραφή, ακόμη και αν το νέο περιεχόμενο διαφέρει"""
        # Για να διαπιστώσουμε ότι η εγγραφή δεν συνέβη χρησιμοποιούμε την corsor.rowcount
        # η οποία επιστρέφει τον αριθμό τον σειρών/Row που έχουν αλλαχθεί. Αν αριθμός < 0, δεν έγινε αλλαγή λόγω ON CONFLICT(message_id)
        self.initialize()
        connection = None
        try:
            message_dict = message.model_dump()
            message_dict["created_at"] = message.created_at.isoformat()
            connection = sqlite3.connect(self.db_path)
            cursor = connection.cursor()
            cursor.execute("""INSERT INTO message (message_id, author_id, role, created_at, text, in_reply_to_id) VALUES (?,?,?,?,?,?) ON CONFLICT(message_id) DO NOTHING""", list(message_dict.values()))
            connection.commit()
            if cursor.rowcount <=0:
                return False
            return True
        except sqlite3.Error as e:
            print(e)
            raise
        finally:
            if connection is not None:
                connection.close()


    def get(self, message_id: str) -> SupportMessage | None:
        """Η get(message_id): Αναζητά το συγκεκριμένο ID. Επιστρέφει SupportMessage αν υπάρχει. Επιστρέφει None αν δεν υπάρχει."""
        connection = None
        try:
            connection = sqlite3.connect(self.db_path)
            cursor = connection.cursor()
            message = cursor.execute("""SELECT * FROM message WHERE message_id=(?)""",(message_id,))
            message = message.fetchone()
            if message is None:
                return None
            return SupportMessage(message_id=message[0],author_id=message[1],role=message[2],created_at=message[3],text=message[4],in_reply_to_id=message[5])
        except sqlite3.Error as e:
            print(e)
            raise
        finally:
            if connection is not None:
                connection.close()


    def count(self) -> int:
        """Η count() επιστρέφει το πλήθος των αποθηκευμένων μηνυμάτων στο db, χρησιμοποιώντας COUNT(*)"""
        connection = None
        try:
            connection = sqlite3.connect(self.db_path)
            cursor = connection.cursor()
            cursor.execute("SELECT COUNT(message_id) FROM message")
            return cursor.fetchone()[0]
        except sqlite3.Error as e:
            print(e)
            raise
        finally:
            if connection is not None:
                connection.close()

    def get_recent(self, limit: int = 20, *, role: str | None = None, offset: int = 0) -> list[SupportMessage]:
        """Επιστρέφει έως limit μηνύματα, με τα νεότερα created_at πρώτα.
        Σε ίδια ημερομηνία χρησιμοποιεί το message_id ως δεύτερο κριτήριο ταξινόμησης.
        Απαιτεί θετικό ακέραιο limit."""
        if type(limit) is not int or limit <= 0:
            raise ValueError("Limit must be a positive integer")
        if type(offset) is not int or offset < 0:
            raise ValueError("Offset must be a positive (including 0) integer")
        if role not in ("customer","agent",None):
            raise ValueError("role can either be 'customer', 'agent' or None")
        connection = None
        recent = []
        try:
            connection = sqlite3.connect(self.db_path)
            cursor = connection.cursor()
            cursor.execute("SELECT * FROM message WHERE (? IS NULL OR role = ?) ORDER BY  created_at DESC , message_id DESC LIMIT  (?) OFFSET (?)", (role,role,limit,offset))
            for row in cursor.fetchall():
                recent.append(SupportMessage(message_id=row[0],author_id=row[1],role=row[2],created_at=row[3],text=row[4],in_reply_to_id=row[5]))
            return recent
        except sqlite3.Error as e:
            print(e)
            raise
        finally:
            if connection is not None:
                connection.close()

    def iter_analytics_rows(self) -> Iterator[dict]:
        connection = None
        try:
            connection = sqlite3.connect(self.db_path)
            cursor = connection.cursor()
            rows = cursor.execute("""SELECT message_id, author_id, role, created_at, in_reply_to_id FROM message""")

            for value in rows:
                yield {"message_id" : value[0],"author_id" : value[1], "role" : value[2], "created_at" : value[3],"in_reply_to_id" : value[4]}
        except sqlite3.Error as e:
            print(e)
            raise
        finally:
            if connection is not None:
                connection.close()

class MessageImportService:
    def __init__(self,repository: MessageRepository):
        self.repository = repository


    def import_csv(self, reader: TwitterCsvReader) -> dict:
        """Η import_csv(reader) χρησιμοποιεί τις κλάσεις που έχουμε ήδη κατασκευάσει και παράγει ενα dictionary με πληροφορίες:
        {"processed", "inserted": , "duplicates": , "invalid": , "errors": [{"record": 5,"reason": ""}]}\n
        Στην ουσία λαμβάνει τις έγγραφες του .csv αρχείου και τις προσθέτει στο database καί παράγει πληροφορίες\n
        σχετικά με το ποίες έγιναν δεκτές, ποιές ήταν διπλότυπες και ποιές ήταν άκυρες
        """
        processed = inserted = duplicates = invalid = 0
        errors = []
        for index, row in enumerate(reader.iter_rows()):
            try:
                message = reader.parse_row(row) # Converting the CSV row into a  SupportMessage object
            except (ValueError, sqlite3.Error) as e:
                invalid += 1
                if len(errors) < 20:
                    errors.append({"record": index + 1,"reason": str(e)})
            else:
                if self.repository.add(message):
                    inserted += 1
                else:
                    duplicates += 1
        processed = inserted + duplicates + invalid
        return {"processed": processed,"inserted": inserted,"duplicates": duplicates,"invalid": invalid,
                "errors": errors}

class AnalyticsService:
    """AnalyticsService class, provides analytics for the data that is present in the database"""
    def __init__(self, repository: MessageRepository):
        self.repository = repository


    def load_dataframe(self) -> pd.DataFrame:
        """Creates a pandas table from the database data.\n
        Returns a Pandas dataframe."""
        df = pd.DataFrame.from_records(self.repository.iter_analytics_rows(),columns=("message_id","author_id","role","created_at","in_reply_to_id"))
        df["created_at"] = pd.to_datetime(df["created_at"],format="ISO8601", utc=True)
        return df
    def summary(self, df: pd.DataFrame) -> dict:
        """Returns useful information about the dataframe table\n
        dict {total_messages,customer_messages(total),agent_messages(total),unique_authors(total)}
        """
        return {"total_messages" : len(df),
                 "customer_messages" : len(df[df["role"] == "customer"]),
                 "agent_messages" : len(df[df["role"] == "agent"]),
                 "unique_authors" : df["author_id"].nunique()} #df[df["role"] == "customer"]



    def daily_volume(self, df: pd.DataFrame) -> list[dict]:
        """Groups customer messages and agent messages by the date"""
        group_days = []
        daily = df.groupby(df["created_at"].dt.date)
        for day,group in daily:
            group_days.append({"date": str(day), "total_messages" : len(group),"customer_messages" : len(group[group["role"]=="customer"]),"agent_messages" : len(group[group["role"]=="agent"])})
        return group_days

    def first_response_times(self, df: pd.DataFrame) -> pd.DataFrame:
        """Takes the existing dataframe and filters it.\n
         For customer messages that have multiple responses by agents, only the newsest one is selected (in seconds).\n
          Then a new table is constructed. """
        customers = df[df["role"]=="customer"] #New dataframe -> customer only rows
        agents = df[df["role"]=="agent"] #New dataframe -> agent only rows
        #new_fd is a dataframe created from the above 2 dataframes. We check if for the customer's message ID, there is a already a response from agent
        new_df = pd.merge(customers,agents,how="inner",left_on="message_id",right_on="in_reply_to_id",suffixes=("_customer", "_agent"))
        differences = new_df.created_at_agent - new_df.created_at_customer
        new_df["response_seconds"] = differences.dt.total_seconds()
        valid_responses = new_df[new_df["response_seconds"] >= 0]
        format_df = (
            valid_responses
            .groupby("message_id_customer", as_index=False)["response_seconds"]
            .min()
        )
        format_df = format_df.rename(columns={"message_id_customer":"customer_message_id"})
        return  format_df

    def response_summary(self, df: pd.DataFrame) -> dict:
        """Returns a comprehensive summary about the data inside the dataframe."""
        data_summary = self.summary(df)
        message_responses = self.first_response_times(df)
        customer_messages = data_summary["customer_messages"]
        answered = len(message_responses)
        unanswered = data_summary["customer_messages"] - answered
        responses_seconds = message_responses.response_seconds
        response_analysis = {"customer_messages": customer_messages,"answered_customer_messages": answered,
                    "unanswered_customer_messages": unanswered,"response_rate": answered / customer_messages if customer_messages > 0 else 0.0,
                    "mean_first_response_seconds": float(responses_seconds.mean()) if answered > 0 else None,
                    "median_first_response_seconds": float(responses_seconds.median()) if answered > 0 else None
}
        return response_analysis


if __name__ == "__main__":

    data = {
        "message_id": " msg-001",
        "author_id": " customer-001 ",
        "role": "customer",
        "created_at": "2026-11-15T12:00:00+02:00",
        "text": "  My order has not arrived.  ",
        "in_reply_to_id": None
    }

    reader = TwitterCsvReader(Path("sample_twitter.csv"))
    repo = MessageRepository(Path("message_DataBase2.db"))
    print(repo.get_recent())
    message_service = MessageImportService(repo)
    log = message_service.import_csv(reader)
    print(log)
    analysis = AnalyticsService(repo)
    df = analysis.load_dataframe()
    print(analysis.summary(df))
    info = analysis.daily_volume(df)
    analysis.first_response_times(df)
    print(analysis.response_summary(df))
    '''
    for row in reader.iter_rows():
        message = reader.parse_row(row)
        #print(message.message_id, message.role, message.in_reply_to_id)
        if repo.add(message):
            print("New Entry accepted")
        else:
            print("Same entry exists-> No save")
    
    print( f"The message ID found" if repo.get("119237") else "Not Found")
    print(f"Table rows {repo.count()}")
    
    sorted_messages = repo.get_recent(5)
    
    for row in sorted_messages:
        print(row)'''

    #print(next(repo.iter_analytics_rows()))