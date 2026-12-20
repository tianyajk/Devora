from app.api.activity import create_activity_router

router = create_activity_router(
    "ci",
    tag="CI",
    label="CI 运行记录",
    has_extra=True,
)
