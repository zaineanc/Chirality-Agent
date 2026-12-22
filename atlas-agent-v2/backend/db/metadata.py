from sqlalchemy import MetaData

# Every table registers here (the tables_*.py files); create_all and the migrations read it.
metadata = MetaData()
