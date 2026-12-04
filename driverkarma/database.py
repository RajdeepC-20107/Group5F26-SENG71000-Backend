"""The one Supabase client shared by every DAO"""
from supabase import create_client

from driverkarma.config import SUPABASE_SECRET_KEY, SUPABASE_URL

supabase = create_client(SUPABASE_URL, SUPABASE_SECRET_KEY)
