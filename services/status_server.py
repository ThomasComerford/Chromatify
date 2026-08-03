from flask import Flask, request

from model.job_state import JobStatusEnum
from services.job_status_store import JobStatusStore

job_status_store = JobStatusStore()

status_app = Flask(__name__)

@status_app.route("/status", methods=["POST"])
def update_status():

    data = request.get_json()

    if data is None:
        return {"ok": False, "error": "No data provided"}, 400

    new_data = {}

    if "status" in data:
        new_data["status"] = JobStatusEnum(data["status"])
    if "progress" in data:
        new_data["progress"] = data["progress"]
    if "message" in data:
        new_data["message"] = data["message"]
    if "start_time" in data:
        new_data["start_time"] = data["start_time"]
    if "end_time" in data:
        new_data["end_time"] = data["end_time"]

    job_status_store.update(**new_data)
    return {"ok": True}
