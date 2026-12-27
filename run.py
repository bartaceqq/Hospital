class Run:
    def __init__(self, hospital):
        self.hospital = hospital

        self.process_count = 1
        self.mode = "ALL"
        self.result_limit = None
        self.time_limit_seconds = None

        self.workers = []
        self.worker_stats = {}

        self.start_time = None
        self.end_time = None
        self.is_paused = False
        self.stop_reason = None

        self.found = 0
        self.saved = 0
        self.save_limit = 10
        self.output_folder = None


