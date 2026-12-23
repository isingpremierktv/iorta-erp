-- Phase 0 starter data: permissions, roles, and company-wide settings.
-- Run after iorta_schema.sql.  No users or passwords are created here.
USE iorta;

INSERT INTO sec_permission (code, module, description) VALUES
  ('users.manage',            'sec',  'Create and edit user accounts'),
  ('branches.manage',         'org',  'Create and edit branches'),
  ('settings.manage',         'org',  'Change company and branch settings'),
  ('login.skip_punch_check',  'sec',  'Log in without a DTR punch-in (head office staff, administrator)'),
  ('pos.sell',                'pos',  'Take orders and check rooms in and out'),
  ('pos.void_line',           'pos',  'Void an order line before it is served'),
  ('pos.approve_return',      'pos',  'Approve a returned order'),
  ('pos.discount',            'pos',  'Give a discount'),
  ('pos.refund',              'pos',  'Refund or issue a credit memo'),
  ('pos.deposit_forfeit',     'pos',  'Forfeit or refund a deposit'),
  ('rates.edit',              'rate', 'Edit rate plans'),
  ('inv.count_approve',       'inv',  'Approve stock counts'),
  ('transfer.approve',        'inv',  'Approve branch transfers'),
  ('jo.acknowledge',          'jo',   'Acknowledge and assign job orders');

INSERT INTO sec_role (code, name) VALUES
  ('admin',          'System administrator'),
  ('ho_manager',     'Head office manager'),
  ('branch_manager', 'Branch manager / supervisor'),
  ('cashier',        'Cashier'),
  ('waiter',         'Waiter');

INSERT INTO sec_role_permission (role_id, permission_code)
SELECT r.id, p.code FROM sec_role r JOIN sec_permission p
WHERE r.code = 'admin'
   OR (r.code = 'ho_manager'     AND p.code IN ('login.skip_punch_check','rates.edit','transfer.approve','jo.acknowledge','inv.count_approve','settings.manage'))
   OR (r.code = 'branch_manager' AND p.code IN ('pos.sell','pos.void_line','pos.approve_return','pos.discount','pos.refund','pos.deposit_forfeit','inv.count_approve'))
   OR (r.code = 'cashier'        AND p.code IN ('pos.sell'))
   OR (r.code = 'waiter'         AND p.code IN ('pos.sell'));

INSERT INTO org_setting (branch_id, setting_key, value_type, value, description) VALUES
  (NULL, 'login.require_punch_in', 'bool', 'true', 'Tablet/POS login only after a DTR punch-in'),
  (NULL, 'login.idle_minutes',     'int',  '5',    'Lock the screen after this many idle minutes'),
  (NULL, 'branch.setup',           'text', 'full', 'full = locked server + tablets; compact = branch PC is also the cashier'),
  (NULL, 'recon.deposit_days',     'text', 'Mon,Wed,Fri', 'Days the branch deposits cash collections to the bank'),
  (NULL, 'recon.cash_variance_tolerance', 'decimal', '0.00', 'Deposit vs expected difference allowed before it is flagged');

-- Payment channels (add new ones as rows; no code change needed).
INSERT INTO pos_payment_method (code, name, method_type, provider, opens_drawer, needs_reference, sort_order) VALUES
  ('CASH',  'Cash',                 'cash',          NULL,    TRUE,  FALSE, 10),
  ('GCASH', 'GCash',                'ewallet',       'GCash', FALSE, TRUE,  20),
  ('CARD',  'Credit / debit card',  'card',          NULL,    FALSE, TRUE,  30),
  ('QR',    'QR Ph',                'qr',            NULL,    FALSE, TRUE,  40),
  ('BANK',  'Online bank transfer', 'bank_transfer', NULL,    FALSE, TRUE,  50),
  ('DEP',   'Deposit applied',      'deposit',       NULL,    FALSE, FALSE, 90);
