from sqlalchemy.orm import sessionmaker

from app.db.connection import engine

# 共享工厂；每个工作单元独立创建和关闭 Session。
SessionLocal = sessionmaker(bind=engine)
