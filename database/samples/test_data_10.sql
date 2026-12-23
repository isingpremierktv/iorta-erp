-- Reconciliation: cash from two shifts swept into one bank deposit, and a GCash
-- merchant report matched to POS payments, with one payment missing from the report.
-- Run after iorta_schema.sql and seed_phase0.sql (stand-alone; makes its own branch).
USE iorta;
INSERT INTO org_company(name) VALUES ('Recon Test Co');            SET @co=LAST_INSERT_ID();
INSERT INTO org_branch(company_id,code,name) VALUES (@co,'RC1','Recon Branch'); SET @br=LAST_INSERT_ID();
INSERT INTO sec_user(username,password_hash,display_name) VALUES ('rc_cashier','x','Cashier'); SET @u=LAST_INSERT_ID();
INSERT INTO sec_user(username,password_hash,display_name) VALUES ('rc_ho','x','HO Accounting'); SET @ho=LAST_INSERT_ID();
INSERT INTO pos_terminal(branch_id,name,terminal_type,issues_invoices) VALUES (@br,'Cashier','cashier',1); SET @t=LAST_INSERT_ID();
INSERT INTO fin_bank_account(company_id,bank_name,account_name,account_no_masked) VALUES (@co,'BDO','i-Sing collections','****1234'); SET @bank=LAST_INSERT_ID();
SET @cash=(SELECT id FROM pos_payment_method WHERE code='CASH'), @gc=(SELECT id FROM pos_payment_method WHERE code='GCASH');

-- Two closed shifts, Saturday and Sunday, each with a float of 2,000
SET @s1=UUID(), @s2=UUID(), @o1=UUID(), @o2=UUID();
INSERT INTO pos_shift(id,branch_id,terminal_id,business_date,shift_no,opened_by,opened_at,opening_float,status,closed_by,closed_at) VALUES
 (@s1,@br,@t,CURDATE()-INTERVAL 3 DAY,1,@u,NOW()-INTERVAL 3 DAY,2000,'closed',@u,NOW()-INTERVAL 3 DAY),
 (@s2,@br,@t,CURDATE()-INTERVAL 2 DAY,1,@u,NOW()-INTERVAL 2 DAY,2000,'closed',@u,NOW()-INTERVAL 2 DAY);
INSERT INTO pos_order(id,branch_id,order_no,business_date,order_type,opened_by,opened_at,grand_total,status) VALUES
 (@o1,@br,'RC-1',CURDATE()-INTERVAL 3 DAY,'walk_in',@u,NOW()-INTERVAL 3 DAY,9000,'paid'),
 (@o2,@br,'RC-2',CURDATE()-INTERVAL 2 DAY,'walk_in',@u,NOW()-INTERVAL 2 DAY,7500,'paid');
INSERT INTO pos_payment(id,order_id,shift_id,method_id,amount,reference_no,received_by,received_at) VALUES
 (UUID(),@o1,@s1,@cash,6000,NULL,@u,NOW()-INTERVAL 3 DAY),
 (UUID(),@o1,@s1,@gc,1500,'GC-1001',@u,NOW()-INTERVAL 3 DAY),
 (UUID(),@o1,@s1,@gc,1500,'GC-1002',@u,NOW()-INTERVAL 3 DAY),
 (UUID(),@o2,@s2,@cash,4500,NULL,@u,NOW()-INTERVAL 2 DAY),
 (UUID(),@o2,@s2,@gc,3000,'GC-1003',@u,NOW()-INTERVAL 2 DAY);
-- Cashiers' counted cash (float included)
INSERT INTO pos_shift_remittance(shift_id,method_id,declared_amount,declared_by,declared_at,expected_amount) VALUES
 (@s1,@cash,8000,@u,NOW()-INTERVAL 3 DAY,8000),
 (@s2,@cash,6500,@u,NOW()-INTERVAL 2 DAY,6500);

SELECT 'Cash waiting to be deposited' what, SUM(cash_to_deposit) amount FROM v_rec_cash_undeposited WHERE branch_id=@br;

-- Monday deposit sweeps both shifts. Slip says 10,400: P100 less than expected.
SET @dep=UUID();
INSERT INTO rec_cash_deposit(id,branch_id,bank_account_id,deposit_no,deposit_date,period_from,period_to,expected_amount,deposited_amount,slip_reference,deposited_by,status)
SELECT @dep,@br,@bank,'DEP-0001',CURDATE(),MIN(business_date),MAX(business_date),SUM(cash_to_deposit),10400,'SLIP-889',@u,'deposited'
  FROM v_rec_cash_undeposited WHERE branch_id=@br;
INSERT INTO rec_cash_deposit_shift(deposit_id,shift_id,cash_amount) SELECT @dep,shift_id,cash_to_deposit FROM v_rec_cash_undeposited WHERE branch_id=@br;
-- Head office confirms from the bank statement
UPDATE rec_cash_deposit SET bank_confirmed_amount=10400, bank_confirmed_date=CURDATE(), confirmed_by=@ho,
       status=IF(deposited_amount=expected_amount,'bank_confirmed','variance'),
       variance_note=IF(deposited_amount=expected_amount,NULL,'Slip short of verified cash') WHERE id=@dep;
SELECT deposit_no, expected_amount, deposited_amount, deposited_amount-expected_amount diff, status FROM rec_cash_deposit WHERE id=@dep;
SELECT 'Undeposited after sweep' what, COUNT(*) shifts FROM v_rec_cash_undeposited WHERE branch_id=@br;

-- GCash merchant report: GC-1001 and GC-1003 appear; GC-1002 is missing; one extra line unknown to the POS.
INSERT INTO rec_settlement_source(name,method_id,bank_account_id,expected_fee_pct) VALUES ('GCash merchant',@gc,@bank,2.0); SET @src=LAST_INSERT_ID();
SET @imp=UUID();
INSERT INTO rec_settlement_import(id,source_id,file_name,file_sha256,period_from,period_to,line_count,gross_total,fee_total,net_total,imported_by)
VALUES (@imp,@src,'gcash_report.csv',SHA2('demo',256),CURDATE()-INTERVAL 3 DAY,CURDATE()-INTERVAL 2 DAY,3,5000,100,4900,@ho);
INSERT INTO rec_settlement_line(id,import_id,txn_at,reference_no,branch_id,gross_amount,fee_amount,net_amount) VALUES
 (UUID(),@imp,NOW()-INTERVAL 3 DAY,'GC-1001',@br,1500,30,1470),
 (UUID(),@imp,NOW()-INTERVAL 2 DAY,'GC-1003',@br,3000,60,2940),
 (UUID(),@imp,NOW()-INTERVAL 2 DAY,'GC-7777',@br, 500,10, 490);
-- Auto-match on reference + amount
UPDATE rec_settlement_line l JOIN pos_payment p ON p.reference_no=l.reference_no AND p.amount=l.gross_amount AND p.method_id=@gc
   SET l.payment_id=p.id, l.match_status='auto', l.matched_at=NOW() WHERE l.import_id=@imp;
SELECT reference_no, gross_amount, match_status FROM rec_settlement_line WHERE import_id=@imp ORDER BY reference_no;
SELECT 'In POS but not in GCash report' what, reference_no, amount FROM v_rec_missing_in_merchant WHERE branch_id=@br;
