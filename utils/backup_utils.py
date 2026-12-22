import os
import shutil
import zipfile

from datetime import datetime
from django.conf import settings


# عدد النسخ المسموح الاحتفاظ بها
MAX_BACKUPS = 10


def delete_old_backups(backup_dir):

    # جميع ملفات ZIP
    backup_files = [

        os.path.join(backup_dir, file)

        for file in os.listdir(backup_dir)

        if file.endswith('.zip')

    ]


    # ترتيب حسب تاريخ الإنشاء
    backup_files.sort(
        key=os.path.getmtime
    )


    # حذف النسخ القديمة
    while len(backup_files) > MAX_BACKUPS:

        old_file = backup_files.pop(0)

        os.remove(old_file)


def create_backup():

    # ملف قاعدة البيانات الأصلي
    source_db = settings.DATABASES['default']['NAME']


    # فولدر النسخ الاحتياطية
    backup_dir = os.path.join(
        settings.BASE_DIR,
        'backups'
    )


    # إنشاء الفولدر إذا لم يكن موجودًا
    os.makedirs(
        backup_dir,
        exist_ok=True
    )


    # اسم النسخة
    timestamp = datetime.now().strftime(
        "%Y_%m_%d_%H_%M_%S"
    )


    zip_name = f'backup_{timestamp}.zip'


    zip_path = os.path.join(
        backup_dir,
        zip_name
    )


    # إنشاء ملف ZIP
    with zipfile.ZipFile(
        zip_path,
        'w',
        zipfile.ZIP_DEFLATED
    ) as zipf:

        zipf.write(
            source_db,
            arcname='db.sqlite3'
        )


    # حذف النسخ القديمة
    delete_old_backups(backup_dir)


    return zip_path