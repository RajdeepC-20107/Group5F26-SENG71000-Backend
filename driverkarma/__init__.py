"""DriverKarma backend, split into layers that match the design:

- controllers/  receive HTTP requests and return responses (FastAPI routers)
- services/     the use case logic: logging in, scoring and saving a drive, reading scores
- daos/         the only code that talks to Supabase (database tables and the Storage bucket)
- models/       the shapes of the data passed between the layers
"""
