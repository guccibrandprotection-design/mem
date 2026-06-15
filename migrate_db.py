import json
import base64
import re
import os

DB_FILE = 'database.json'
UPLOAD_DIR = 'uploads'
os.makedirs(UPLOAD_DIR, exist_ok=True)

db = json.load(open(DB_FILE, 'r', encoding='utf-8'))
migrated = 0

for k, v in db.items():
    thumb = v.get('thumbnail', '')
    print(f"ID: {k}")
    print(f"  Title: {v.get('title', '?')}")
    is_b64 = thumb.startswith('data:')
    print(f"  Thumbnail: {'BASE64 (' + str(len(thumb)) + ' chars)' if is_b64 else 'URL: ' + thumb[:80]}")
    
    if is_b64:
        # Migrate to file
        match = re.match(r'data:(image/\w+);base64,(.+)', thumb, re.DOTALL)
        if match:
            mime = match.group(1)
            raw = match.group(2)
            ext = 'png' if 'png' in mime else ('webp' if 'webp' in mime else 'jpg')
            fname = f"{k}-thumb.{ext}"
            fpath = os.path.join(UPLOAD_DIR, fname)
            with open(fpath, 'wb') as f:
                f.write(base64.b64decode(raw))
            v['thumbnail'] = f'/uploads/{fname}'
            migrated += 1
            print(f"  -> Migrated to: /uploads/{fname}")
    
    # Also fix sub-images
    subs = v.get('subImages', [])
    new_subs = []
    for i, img in enumerate(subs):
        if img.startswith('data:'):
            match = re.match(r'data:(image/\w+);base64,(.+)', img, re.DOTALL)
            if match:
                mime = match.group(1)
                raw = match.group(2)
                ext = 'png' if 'png' in mime else 'jpg'
                fname = f"{k}-sub{i}.{ext}"
                fpath = os.path.join(UPLOAD_DIR, fname)
                with open(fpath, 'wb') as f:
                    f.write(base64.b64decode(raw))
                new_subs.append(f'/uploads/{fname}')
                print(f"  -> Sub-image {i} migrated: /uploads/{fname}")
        else:
            new_subs.append(img)
    v['subImages'] = new_subs
    
    print()

if migrated > 0:
    with open(DB_FILE, 'w', encoding='utf-8') as f:
        json.dump(db, f, ensure_ascii=False, indent=2)
    print(f"Migration complete: {migrated} items updated in database.json")
else:
    print("No base64 items found - database is clean!")

print(f"\nTotal items in DB: {len(db)}")
