"""List all collections in the database."""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database.operations import get_collections

collections_dict = get_collections()

print("="*80)
print("ALL COLLECTIONS IN DATABASE:")
print("="*80)

for collection_name in collections_dict.keys():
    collection = collections_dict[collection_name]
    count = collection.count_documents({})
    print(f"\n{collection_name}: {count:,} documents")

print("\n" + "="*80)
