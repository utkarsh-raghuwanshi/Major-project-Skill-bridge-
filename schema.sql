-- SkillBridge schema (MySQL 8+ / MariaDB 10.5+)
-- Based on the project ER diagram. Additions: Organization, Shortlist,
-- Profile.interests, Opportunity.org_id/created_at, FKs on User_Badge.
CREATE DATABASE IF NOT EXISTS SkillBridge CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE SkillBridge;

CREATE TABLE IF NOT EXISTS User (
    user_id       INT AUTO_INCREMENT PRIMARY KEY,
    username      VARCHAR(100) NOT NULL,
    email         VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    user_type     VARCHAR(30)  NOT NULL,           -- 'Student' or 'Company'
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS Fields (
    field_id   INT AUTO_INCREMENT PRIMARY KEY,
    field_name VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS Profile (
    profile_id     INT AUTO_INCREMENT PRIMARY KEY,
    user_id        INT NOT NULL UNIQUE,
    field_id       INT NOT NULL,
    bio            TEXT,
    interests      VARCHAR(255),
    experience     VARCHAR(255),
    portfolio_link VARCHAR(500),
    FOREIGN KEY (user_id)  REFERENCES User(user_id)   ON DELETE CASCADE,
    FOREIGN KEY (field_id) REFERENCES Fields(field_id)
);

CREATE TABLE IF NOT EXISTS Skills (
    skill_id   INT AUTO_INCREMENT PRIMARY KEY,
    field_id   INT NOT NULL,
    skill_name VARCHAR(150) NOT NULL,
    FOREIGN KEY (field_id) REFERENCES Fields(field_id)
);

CREATE TABLE IF NOT EXISTS User_Skills (
    user_skill_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id       INT NOT NULL,
    skill_id      INT NOT NULL,
    skill_level   VARCHAR(30),
    FOREIGN KEY (user_id)  REFERENCES User(user_id)   ON DELETE CASCADE,
    FOREIGN KEY (skill_id) REFERENCES Skills(skill_id),
    UNIQUE (user_id, skill_id)
);

CREATE TABLE IF NOT EXISTS Roadmaps (
    roadmap_id  INT AUTO_INCREMENT PRIMARY KEY,
    field_id    INT NOT NULL,
    skill_id    INT NOT NULL,
    step_no     INT NOT NULL,
    description TEXT,
    FOREIGN KEY (field_id) REFERENCES Fields(field_id),
    FOREIGN KEY (skill_id) REFERENCES Skills(skill_id),
    UNIQUE (field_id, step_no)
);

CREATE TABLE IF NOT EXISTS Badges (
    badge_id    INT AUTO_INCREMENT PRIMARY KEY,
    skill_id    INT NOT NULL,
    badge_name  VARCHAR(150) NOT NULL,
    description TEXT,
    FOREIGN KEY (skill_id) REFERENCES Skills(skill_id)
);

CREATE TABLE IF NOT EXISTS User_Badge (
    user_badge_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id       INT NOT NULL,
    badge_id      INT NOT NULL,
    earned_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id)  REFERENCES User(user_id)    ON DELETE CASCADE,
    FOREIGN KEY (badge_id) REFERENCES Badges(badge_id),
    UNIQUE (user_id, badge_id)
);

CREATE TABLE IF NOT EXISTS Organization (
    org_id      INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT NOT NULL UNIQUE,
    org_name    VARCHAR(200) NOT NULL,
    location    VARCHAR(150),
    website     VARCHAR(500),
    description TEXT,
    FOREIGN KEY (user_id) REFERENCES User(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS Opportunity (
    opportunity_id INT AUTO_INCREMENT PRIMARY KEY,
    field_id       INT NOT NULL,
    org_id         INT NULL,                        -- NULL for seeded listings
    title          VARCHAR(200) NOT NULL,
    organization   VARCHAR(200) NOT NULL,
    type           VARCHAR(50)  NOT NULL,
    location       VARCHAR(150),
    description    TEXT,
    created_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (field_id) REFERENCES Fields(field_id),
    FOREIGN KEY (org_id)   REFERENCES Organization(org_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS Shortlist (
    shortlist_id INT AUTO_INCREMENT PRIMARY KEY,
    org_id       INT NOT NULL,
    user_id      INT NOT NULL,
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (org_id)  REFERENCES Organization(org_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES User(user_id)        ON DELETE CASCADE,
    UNIQUE (org_id, user_id)
);
