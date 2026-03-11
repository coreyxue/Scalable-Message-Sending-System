-- Seed users for development / demo login picker.
-- Passwords are intentionally omitted — this is mock SSO.

INSERT IGNORE INTO users (id, username, email) VALUES
    ('11111111-0000-0000-0000-000000000001', 'alice', 'alice@example.com'),
    ('11111111-0000-0000-0000-000000000002', 'bob',   'bob@example.com'),
    ('11111111-0000-0000-0000-000000000003', 'carol', 'carol@example.com'),
    ('11111111-0000-0000-0000-000000000004', 'dave',  'dave@example.com'),
    ('11111111-0000-0000-0000-000000000005', 'eve',   'eve@example.com');
