# Planning workflow and Bedrock setup

## Local development

Install the backend and optimizer dependencies with the project virtual environment. Run from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pip install -r tests/requirements.txt
.\.venv\Scripts\python.exe -m pytest backend/app/intelligence/tests/test_workflow.py
```

The default environment is:

```dotenv
LLM_PROVIDER=mock
AWS_REGION=
BEDROCK_MODEL_ID=
```

Call the Python service with a validated Farm and OptimizeRequest. The demo farm uses the existing local weather and market providers. For a crisis, pass an approved prior_plan, a Disruption, and optional inventory containing batches as [crop_id, harvest_date, kg], standing quantities by crop, realized revenue and committed cost in paise.

```python
from backend.app.intelligence.workflow import PlanningWorkflow

workflow = PlanningWorkflow("data/planning.sqlite")
draft = workflow.start(farm, request, "Schedule my harvest", language="bn")
thread_id = draft["thread_id"]
# From a separate handler after the farmer explicitly approves:
approved = workflow.resume(thread_id, True)
```

The coordinator starts weather, market and resource collection in parallel. After joining their results, the graph selects normal planning or crisis assessment, runs CP-SAT, reconciles finances and checks the outcome. Missing inputs or an unusable schedule end at the conflict node. The advisor presents the valid plan and pauses for approval. Rejection ends the workflow. Approval saves the verified schedule in the local approved_workflow_plans table.

Use one workflow instance per local service process. SQLite stores checkpoints across restarts. For multiple AWS service instances, migrate to a compatible PostgresSaver backed by RDS PostgreSQL, store approved schedules transactionally with a unique thread ID, and bind each thread to its authenticated farm owner. The backend planning API starts this graph using the selected market snapshot. The plan ID identifies its checkpoint, and the plan approval endpoint resumes the corresponding pending thread.

## Activate Bedrock later

1. In the AWS Bedrock console choose a region and a model that supports Converse. Complete any subscription or provider prerequisites for that model. [AWS model access](https://docs.aws.amazon.com/bedrock/latest/userguide/model-access.html)
2. Assign the backend an IAM role granting bedrock:InvokeModel for the selected model ARN. If using an inference profile, authorize the profile and the required destination model resources. Use the boto3 credential chain, such as an instance role or an authenticated local AWS profile. [AWS Converse API permissions](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html)
3. Set LLM_PROVIDER=bedrock, AWS_REGION to the selected region and BEDROCK_MODEL_ID to the exact Converse model or inference profile identifier. Restart the backend with those environment variables available. Standalone Python callers must export them or load the project dotenv file.
4. Run a valid planning request. Confirm the workflow reports provider BedrockLLM. A provider value of template indicates that the request used deterministic fallback. The model selects a grounded statement from supplied facts in one Converse request. The service renders amounts and allocations from verified results.
5. Return to local mock operation by setting LLM_PROVIDER=mock and restarting.

Automated tests inject a mock Converse client. Real model access and deployment remain unverified.
