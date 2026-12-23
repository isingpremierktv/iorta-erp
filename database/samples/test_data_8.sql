-- Split payment and the end-of-shift remittance report by payment method.
-- Run after iorta_schema.sql and seed_phase0.sql (stand-alone; makes its own branch).
USE iorta;
INSERT INTO org_company(name) VALUES ('Remit Test Co');            SET @co=LAST_INSERT_ID();
INSERT INTO org_branch(company_id,code,name) VALUES (@co,'RT1','Remit Test Branch'); SET @br=LAST_INSERT_ID();
INSERT INTO sec_user(username,password_hash,display_name) VALUES ('remit_cashier','x','Cashier'); SET @u=LAST_INSERT_ID();
INSERT INTO sec_user(username,password_hash,display_name) VALUES ('remit_super','x','Supervisor'); SET @sup=LAST_INSERT_ID();
INSERT INTO pos_terminal(branch_id,name,terminal_type,issues_invoices) VALUES (@br,'Cashier','cashier',1); SET @t=LAST_INSERT_ID();
SET @s=UUID(), @o1=UUID(), @o2=UUID(), @d=UUID();
INSERT INTO pos_shift(id,branch_id,terminal_id,business_date,shift_no,opened_by,opened_at,opening_float) VALUES (@s,@br,@t,CURDATE(),1,@u,NOW(),2000);
-- Bill 1: 3,500 split three ways
INSERT INTO pos_order(id,branch_id,order_no,business_date,order_type,opened_by,opened_at,grand_total) VALUES (@o1,@br,'RT-1',CURDATE(),'walk_in',@u,NOW(),3500);
INSERT INTO pos_payment(id,order_id,shift_id,method_id,amount,tendered,change_given,received_by,received_at) VALUES
  (UUID(),@o1,@s,(SELECT id FROM pos_payment_method WHERE code='CASH'),1500,2000,500,@u,NOW());
INSERT INTO pos_payment(id,order_id,shift_id,method_id,amount,reference_no,received_by,received_at) VALUES
  (UUID(),@o1,@s,(SELECT id FROM pos_payment_method WHERE code='GCASH'),1000,'GC-REF-001',@u,NOW()),
  (UUID(),@o1,@s,(SELECT id FROM pos_payment_method WHERE code='CARD'),1000,'APPR-7788',@u,NOW());
-- Bill 2: 800 by online bank transfer
INSERT INTO pos_order(id,branch_id,order_no,business_date,order_type,opened_by,opened_at,grand_total) VALUES (@o2,@br,'RT-2',CURDATE(),'walk_in',@u,NOW(),800);
INSERT INTO pos_payment(id,order_id,shift_id,method_id,amount,reference_no,received_by,received_at) VALUES
  (UUID(),@o2,@s,(SELECT id FROM pos_payment_method WHERE code='BANK'),800,'BPI-55821',@u,NOW());
-- A walk-in deposit of 500 paid by QR Ph
INSERT INTO pos_deposit(id,branch_id,deposit_no,depositor_name,purpose,amount,balance,created_by) VALUES (@d,@br,'RT-D1','Guest','advance_payment',500,500,@u);
INSERT INTO pos_deposit_move(id,deposit_id,move_type,amount,shift_id,method_id,reference_no,done_by,done_at) VALUES
  (UUID(),@d,'receive',500,@s,(SELECT id FROM pos_payment_method WHERE code='QR'),'QR-9001',@u,NOW());
-- Cashier declares (blind): cash 3,480 (20 short), GCash 1,000, card 1,000, QR 500, bank 800
INSERT INTO pos_shift_remittance(shift_id,method_id,declared_amount,declared_by,declared_at)
  SELECT @s, id, CASE code WHEN 'CASH' THEN 3480 WHEN 'GCASH' THEN 1000 WHEN 'CARD' THEN 1000 WHEN 'QR' THEN 500 WHEN 'BANK' THEN 800 END, @u, NOW()
    FROM pos_payment_method WHERE code IN ('CASH','GCASH','CARD','QR','BANK');
-- After the blind declaration, the server fills in what was expected
UPDATE pos_shift_remittance r JOIN v_shift_remittance v ON v.shift_id=r.shift_id AND v.method_id=r.method_id
   SET r.expected_amount=v.expected_on_hand, r.expected_count=v.txn_count WHERE r.shift_id=@s;
SELECT method_name, txn_count, sales_collected, deposits_received, expected_on_hand, declared_amount, variance
  FROM v_shift_remittance WHERE shift_id=@s ORDER BY sort_order;
