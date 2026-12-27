"""Keep users deletable now that the legacy chatbot app is not installed.

Its tables remain. Django used to clear ``user_id`` on user deletion itself, so
the database constraint has to do that now. Does nothing if the table is absent.
"""

from django.db import migrations

SET_NULL_ON_USER_DELETE = """
DO $$
DECLARE fk record;
BEGIN
  FOR fk IN
    SELECT conname, pg_get_constraintdef(oid) AS definition
    FROM pg_constraint
    WHERE contype = 'f' AND confdeltype = 'a'
      AND conrelid = to_regclass('chatbot_chatsession')
  LOOP
    EXECUTE format('ALTER TABLE chatbot_chatsession DROP CONSTRAINT %I', fk.conname);
    EXECUTE format(
      'ALTER TABLE chatbot_chatsession ADD CONSTRAINT %I %s', fk.conname,
      replace(fk.definition, ' DEFERRABLE', ' ON DELETE SET NULL DEFERRABLE'));
  END LOOP;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("tutor", "0002_migrate_chatbot_data")]

    operations = [
        migrations.RunSQL(sql=[SET_NULL_ON_USER_DELETE], reverse_sql=migrations.RunSQL.noop),
    ]
