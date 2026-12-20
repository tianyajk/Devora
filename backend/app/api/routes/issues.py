from app.api.activity import create_activity_router

router = create_activity_router("issues", tag="Issues", label="Issue")
