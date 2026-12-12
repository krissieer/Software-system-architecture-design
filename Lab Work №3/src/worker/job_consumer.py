from ..ports import DeadLetterPublisher, GradingTaskSource, JobNotFoundError
from .orchestrator import Orchestrator


class JobConsumer:
    """Забирает задачу из очереди и передаёт Orchestrator"""

    def __init__(self, source: GradingTaskSource, dead_letter: DeadLetterPublisher, orchestrator: Orchestrator):
        self._source, self._dead_letter, self._orch = source, dead_letter, orchestrator

    def poll_once(self) -> bool:
        submission_id = self._source.pop_grading()
        
        if submission_id is None:
            return False
       
        try:
            self._orch.process(submission_id)
        except JobNotFoundError:
            self._dead_letter.send_to_dead_letter(submission_id) 
            return True
        
        self._source.ack_grading(submission_id)
        return True
