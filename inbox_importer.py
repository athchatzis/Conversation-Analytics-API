from pathlib import Path
from time import sleep

from numpy.matlib import empty

from models import MessageImportService,TwitterCsvReader, MessageRepository
class CsvInbox:
    """CsvInbox: Class, Takes a path where the root folder will be created to work on.\n
    The path always start from the directory the script is executed and is joined with the given one!
    On that location, inbox, processed and failed files will be created.\n"""
    def __init__(self, root_dir: Path):
        self.root_dir = Path.cwd() / root_dir
        self.inbox_dir = self.root_dir / "inbox" #Εδώ αφήνεις τα νέα CSV.
        self.processed_dir = self.root_dir / "processed" #Εδώ θα πηγαίνει ένα CSV όταν ο importer επιστρέψει report,
        # ακόμη κι αν μέτρησε κάποιες άκυρες γραμμές.
        self.failed_dir = self.root_dir / "failed" #Εδώ θα πηγαίνει ένα CSV που απορρίφθηκε ως αρχείο, π.χ. επειδή λείπει υποχρεωτική στήλη.

    def initialize(self) -> None:
        """Creates the folders 'inbox', 'processed' and 'failed'.\n
        These folders will be used later to store the .csv once the InboxProcessor categorize them to each type"""
        for folder in (self.inbox_dir, self.processed_dir, self.failed_dir):
            folder.mkdir(parents=True, exist_ok=True)
    def pending_files(self) -> list[Path]:
        """Locates all the .csv file located to 'inbox' folder and returns them in ascending order.\n
         for clarity: The 'inbox' folder is where the files must be placed for the whole script to show results"""
        files_found = []
        for file in self.inbox_dir.iterdir():
            if file.is_file() and file.suffix.lower() == ".csv":
                files_found.append(file)

        return sorted(files_found, key=lambda p: p.name.casefold())
class InboxProcessor:
    """InboxProcessor: Class, processes the all the files located to a target directory, creates reports and moves its file to the appropriate destination (processed/failed)\n"""
    def __init__(self,inbox:CsvInbox,import_service:MessageImportService):
        self.inbox = inbox
        self.import_service = import_service

    def get_unique_destination(self, destination: Path) -> Path:
        """get_unique_destination checks if the destination folder already contains the file that is about to be moved.\n
        If the file is already there, it creates a new name for the file"""
        candidate = destination
        i = 1

        while candidate.exists():
            candidate = destination.with_name(
                f"{destination.stem} ({i}){destination.suffix}"
            )
            i += 1

        return candidate

    def run_once(self) -> dict:
        """The main brain of the InboxProcessor. run_once processes each file located to 'inbox' and depending on the structure of each file.\n
         It will be either send to 'processed' or 'failed' folder\n
         The method returns a dictionary with data: {"processed_files" : [],"failed_files" : []}\n
         The [] is also a list of dicts:{"filename": csv_file.name, "report": sql_report} or {"filename": csv_file.name, "reason": error}"""
        processed_files = []
        failed_files = []
        pending_files = self.inbox.pending_files()
        for csv_file in pending_files:
            reader = TwitterCsvReader(csv_file)
            try:
                report = self.import_service.import_csv(reader)
            except ValueError as e:
                destination = self.inbox.failed_dir / csv_file.name
                unique_destination = self.get_unique_destination(destination)
                try:
                    csv_file.rename(unique_destination)
                except OSError as error:
                    print(f"Could not move {csv_file.name} to {unique_destination}: {error}")
                    raise error
                failed_files.append({"filename": csv_file.name, "reason": str(e)})
            else:
                destination = self.inbox.processed_dir / csv_file.name
                unique_destination = self.get_unique_destination(destination)
                try:
                    csv_file.rename(unique_destination)
                except OSError as error:
                    print(f"Could not move {csv_file.name} to {unique_destination}: {error}")
                    raise error
                processed_files.append({"filename": csv_file.name, "report": report})
        return {"processed_files" : processed_files,"failed_files" : failed_files}

class InboxRunner:
    def __init__(self, processor: InboxProcessor, interval_seconds: float = 30):
        """Runs the InboxProcessor constantly"""
        self.processor = processor
        self.interval_seconds = interval_seconds
        self.running = False

    @property
    def interval_seconds(self):
        return self._interval_seconds
    @interval_seconds.setter
    def interval_seconds(self,new_interval):
        if type(new_interval) not in (float,int) or new_interval <= 0 :
            raise ValueError ("Seconds Interval must be a positive number!")
        self._interval_seconds = new_interval


    def run_forever(self) -> None:
        self.running = True
        try:
            while self.running:
                try:
                    report = self.processor.run_once()
                except PermissionError as perm:
                    print(perm)
                else:
                    if report["processed_files"] or report["failed_files"]:
                        print(f"Total Files moved to 'processed' Folder: {len(report['processed_files'])} | Total files moved to 'failed' Folder: {len(report['failed_files'])}")
                sleep(self.interval_seconds)
        except KeyboardInterrupt:
            print("Script Terminated!")
        finally:
            self.stop()
    def stop(self) -> None:
        self.running = False


if __name__ == "__main__":
    box = CsvInbox(Path(""))
    box.initialize()
    db_path = Path(__file__).resolve().with_name("message_DataBase2.db")
    repo = MessageRepository(db_path)
    mess = MessageImportService(repo)
    inbox = InboxProcessor(box,mess)
    #inbox.run_once()
    runner = InboxRunner(inbox,3)
    runner.run_forever()