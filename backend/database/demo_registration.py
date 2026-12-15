"""Forward-only extension of the reviewed roster on local SQLite pairs."""
SIM = [
    """CREATE TABLE main.demo_creator_registrations(
       creator_id INTEGER PRIMARY KEY REFERENCES sim_creators(id),
       username TEXT UNIQUE NOT NULL REFERENCES sim_usernames(username_key),
       core_account_id TEXT UNIQUE NOT NULL REFERENCES core_accounts(id),
       social_account_id TEXT UNIQUE NOT NULL REFERENCES social_accounts(id),
       registered_at INTEGER NOT NULL,
       FOREIGN KEY(creator_id,social_account_id) REFERENCES creator_account_profiles(creator_id,account_id))""",
    """CREATE TRIGGER main.demo_link_owner BEFORE INSERT ON creator_links
       WHEN EXISTS (SELECT 1 FROM demo_creator_registrations r WHERE r.creator_id=NEW.creator_id
       AND (r.core_account_id<>NEW.core_account_id OR r.social_account_id<>NEW.social_account_id))
       BEGIN SELECT RAISE(ABORT,'Creator registration mismatch'); END""",
    """CREATE TRIGGER main.demo_link_binding BEFORE UPDATE OF creator_id,core_account_id,social_account_id ON creator_links
       WHEN EXISTS (SELECT 1 FROM demo_creator_registrations r WHERE r.creator_id IN (NEW.creator_id,OLD.creator_id))
       BEGIN SELECT RAISE(ABORT,'Immutable creator link identity'); END""",
    *[f"""CREATE TRIGGER main.demo_registration_{op} BEFORE {op} ON demo_creator_registrations
        BEGIN SELECT RAISE(ABORT,'Immutable demo registration'); END""" for op in ('UPDATE','DELETE')]
]
