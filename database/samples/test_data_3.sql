USE iorta;
INSERT INTO org_branch(company_id,code,name) VALUES (1,'B02','Second Branch');
INSERT INTO inv_location(branch_id,name,location_type) VALUES (2,'Kitchen','kitchen');
INSERT INTO sec_user(username,password_hash,display_name) VALUES ('ho_mgr','x','HO Manager');
SET @t=UUID(), @l=UUID();
-- Branch 2 asks Branch 1 for pork belly
INSERT INTO inv_transfer(id,transfer_no,from_location_id,to_location_id,transfer_type,from_branch_id,to_branch_id,requesting_branch_id,reason,requested_by,requested_at)
 VALUES (@t,'T-000001',1,2,'branch_to_branch',1,2,2,'Ran out before delivery day',1,NOW());
INSERT INTO inv_transfer_line(id,transfer_id,item_id,uom_id,qty_requested) VALUES (@l,@t,1,1,2);
INSERT INTO inv_transfer_event(id,transfer_id,branch_id,step,done_by,done_at) VALUES (UUID(),@t,2,'request',1,NOW());
