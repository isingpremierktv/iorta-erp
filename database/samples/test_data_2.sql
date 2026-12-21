USE iorta;
SET @s=UUID(), @r=UUID(), @d=UUID(), @o=UUID(), @p=UUID(), @sess=UUID();
INSERT INTO sec_user(username,password_hash,display_name) VALUES ('cashier1','x','Cashier');
INSERT INTO pos_terminal(branch_id,name,terminal_type,issues_invoices) VALUES (1,'Cashier PC','cashier',1);
INSERT INTO pos_payment_method(code,name,method_type) VALUES ('CASH','Cash','cash'),('DEP','Deposit','deposit');
INSERT INTO pos_shift(id,branch_id,terminal_id,business_date,shift_no,opened_by,opened_at) VALUES (@s,1,1,CURDATE(),1,1,NOW());
INSERT INTO room_reservation(id,branch_id,reservation_no,guest_name,room_type_id,room_id,reserved_start,reserved_minutes,deposit_required,status,created_by,confirmed_at)
 VALUES (@r,1,'R-B01-000001','Sample Guest',1,1,'2026-12-24 20:00',180,1000,'confirmed',1,NOW());
INSERT INTO pos_deposit(id,branch_id,deposit_no,reservation_id,depositor_name,purpose,amount,balance,created_by)
 VALUES (@d,1,'D-B01-000001',@r,'Sample Guest','reservation',1000,1000,1);
INSERT INTO pos_deposit_move(id,deposit_id,move_type,amount,shift_id,method_id,done_by,done_at) VALUES (UUID(),@d,'receive',1000,@s,1,1,NOW());
-- guest arrives: visit starts, deposit follows it
INSERT INTO room_session(id,branch_id,room_id,business_date,rate_plan_id,checked_in_at,checked_in_by) VALUES (@sess,1,1,CURDATE(),1,NOW(),1);
UPDATE room_reservation SET status='seated', session_id=@sess WHERE id=@r;
UPDATE pos_deposit SET session_id=@sess WHERE id=@d;
-- checkout: bill 2500, 1000 from deposit
INSERT INTO pos_order(id,branch_id,order_no,business_date,order_type,room_session_id,opened_by,opened_at) VALUES (@o,1,'O-1',CURDATE(),'room',@sess,1,NOW());
INSERT INTO pos_payment(id,order_id,shift_id,method_id,deposit_id,amount,received_by,received_at) VALUES (@p,@o,@s,2,@d,1000,1,NOW());
INSERT INTO pos_deposit_move(id,deposit_id,move_type,amount,shift_id,order_id,payment_id,done_by,done_at) VALUES (UUID(),@d,'apply',1000,@s,@o,@p,1,NOW());
UPDATE pos_deposit SET balance=0,status='applied' WHERE id=@d;
SELECT reservation_no,status,reserved_end FROM room_reservation;
SELECT deposit_no,amount,balance,status FROM pos_deposit;
SELECT move_type,amount FROM pos_deposit_move ORDER BY done_at;
