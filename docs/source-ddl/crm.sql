-- Membership / CRM export (daily CSV). Synthetic, illustrative.
CREATE TABLE members.crm.crm_member (
  crm_member_id      VARCHAR(10)  NOT NULL PRIMARY KEY,
  full_name          VARCHAR(100),
  email              VARCHAR(120),
  phone              VARCHAR(20),
  status             VARCHAR(10),   -- Active, Lapsed, Merged
  joined_date        DATE,
  consent_marketing  CHAR(1),       -- Y, N or empty (unknown)
  consent_profiling  CHAR(1),
  consent_sharing    CHAR(1),
  merged_into        VARCHAR(10) REFERENCES members.crm.crm_member (crm_member_id)  -- explicit duplicate-account mapping, usually empty
);

-- Loyalty cards (daily CSV). The till scans the card number, never the CRM id.
CREATE TABLE members.crm.crm_card (
  card_no            VARCHAR(16)  NOT NULL PRIMARY KEY,
  crm_member_id      VARCHAR(10)  NOT NULL REFERENCES members.crm.crm_member (crm_member_id),
  issued_date        DATE,
  status             VARCHAR(10),   -- Active, Replaced
  replaced_by        VARCHAR(16)    -- for a lost card, the card that replaced it
);
