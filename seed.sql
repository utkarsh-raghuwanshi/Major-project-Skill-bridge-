-- Reference data. Safe to run once on an empty database (init_db.py checks).
USE SkillBridge;

INSERT INTO Fields (field_name) VALUES
('Music'), ('Acting'), ('Painting'), ('Design'), ('IT / Software');

INSERT INTO Skills (field_id, skill_name) VALUES
(1, 'Rhythm Instrument'), (1, 'Melody Instrument'), (1, 'Music Production'), (1, 'Performance'),
(2, 'Acting Fundamentals'), (2, 'Voice and Expression'), (2, 'Camera Practice'), (2, 'Audition Portfolio'),
(3, 'Drawing Basics'), (3, 'Color and Composition'), (3, 'Medium Practice'), (3, 'Portfolio'),
(4, 'Design Fundamentals'), (4, 'Design Tools'), (4, 'Projects'), (4, 'Portfolio and Communication'),
(5, 'Programming'), (5, 'Database'), (5, 'Projects'), (5, 'Git and Version Control');

INSERT INTO Roadmaps (field_id, skill_id, step_no, description) VALUES
(1, 1, 1, 'Learn a basic rhythm instrument'),
(1, 2, 2, 'Learn a basic melody instrument'),
(1, 3, 3, 'Learn music production basics'),
(1, 4, 4, 'Build performance experience and portfolio'),
(2, 5, 1, 'Learn acting fundamentals'),
(2, 6, 2, 'Improve voice and expression'),
(2, 7, 3, 'Practice acting for camera'),
(2, 8, 4, 'Prepare an audition portfolio'),
(3, 9, 1, 'Learn drawing basics'),
(3, 10, 2, 'Learn color and composition'),
(3, 11, 3, 'Practice different art mediums'),
(3, 12, 4, 'Build a painting portfolio'),
(4, 13, 1, 'Learn design fundamentals'),
(4, 14, 2, 'Learn important design tools'),
(4, 15, 3, 'Complete practical design projects'),
(4, 16, 4, 'Build portfolio and communication skills'),
(5, 17, 1, 'Learn programming basics'),
(5, 18, 2, 'Learn database concepts'),
(5, 19, 3, 'Build practical software projects'),
(5, 20, 4, 'Learn Git and version control');

INSERT INTO Badges (skill_id, badge_name, description) VALUES
(1, 'Rhythm Instrument Badge', 'Completed basic rhythm instrument skills'),
(2, 'Melody Instrument Badge', 'Completed basic melody instrument skills'),
(3, 'Music Production Badge', 'Completed basic music production skills'),
(4, 'Performance Badge', 'Completed performance and portfolio skills'),
(5, 'Acting Fundamentals Badge', 'Completed basic acting fundamentals'),
(6, 'Voice and Expression Badge', 'Completed voice and expression skills'),
(7, 'Camera Practice Badge', 'Completed basic camera acting practice'),
(8, 'Audition Portfolio Badge', 'Completed audition portfolio preparation'),
(9, 'Drawing Basics Badge', 'Completed basic drawing skills'),
(10, 'Color and Composition Badge', 'Completed color and composition skills'),
(11, 'Medium Practice Badge', 'Completed practice with different art mediums'),
(12, 'Painting Portfolio Badge', 'Completed painting portfolio preparation'),
(13, 'Design Fundamentals Badge', 'Completed basic design fundamentals'),
(14, 'Design Tools Badge', 'Completed important design tools skills'),
(15, 'Project Skills Badge', 'Completed practical design project work'),
(16, 'Design Portfolio Badge', 'Completed portfolio and communication skills'),
(17, 'Programming Badge', 'Completed programming fundamentals'),
(18, 'Database Badge', 'Completed basic database skills'),
(19, 'Project Development Badge', 'Completed practical software project skills'),
(20, 'Git and Version Control Badge', 'Completed Git and version control skills');

INSERT INTO Opportunity (field_id, title, organization, type, location, description) VALUES
(1, 'Junior Music Producer', 'Creative Studio', 'Project', 'Mumbai', 'Basic music production and music fundamentals required'),
(1, 'Live Music Performer', 'Indie Events', 'Performance', 'Bhopal', 'Looking for singers and instrumentalists for live performances'),
(2, 'Supporting Actor – Short Film', 'Independent Production House', 'Audition', 'Delhi', 'Portfolio and audition profile preferred'),
(2, 'Theatre Actor', 'StageWorks', 'Project', 'Bhopal', 'Seeking actors for a new theatre production'),
(3, 'Art Exhibition Assistant', 'ArtSpace Gallery', 'Project', 'Mumbai', 'Artists needed for exhibition and creative collaboration'),
(4, 'Graphic Design Intern', 'Creative Agency', 'Internship', 'Remote', 'Portfolio and basic design tools required'),
(4, 'UI Design Intern', 'DesignWorks', 'Internship', 'Bangalore', 'Basic UI design and communication skills required'),
(5, 'Frontend Developer Intern', 'TechWorks', 'Internship', 'Remote', 'HTML, CSS, JavaScript and Git basics required');
