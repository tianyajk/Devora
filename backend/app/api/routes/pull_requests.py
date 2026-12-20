from app.api.activity import create_activity_router

router = create_activity_router(
    "pull-requests",
    tag="Pull Requests",
    label="PR",
    has_extra=True,
)
