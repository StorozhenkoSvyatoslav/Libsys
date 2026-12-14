CREATE TABLE alembic_version (
	version_num VARCHAR(32) NOT NULL, 
	CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
CREATE TABLE book (
	id INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	description TEXT, 
	year INTEGER NOT NULL, 
	publisher VARCHAR(150), 
	pages INTEGER NOT NULL, 
	authors VARCHAR(300), 
	illustrations INTEGER DEFAULT '0' NOT NULL CHECK (illustrations >= 0), 
	price NUMERIC(12, 2) DEFAULT '0.00' NOT NULL CHECK (price >= 0), 
	author_id INTEGER NOT NULL, 
	file_path VARCHAR(255), 
	audio_path VARCHAR(255), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	CHECK (year BETWEEN 1 AND 9999), 
	CHECK (pages > 0), 
	FOREIGN KEY(author_id) REFERENCES user (id)
);
CREATE TABLE book_genre (
	book_id INTEGER NOT NULL, 
	genre_id INTEGER NOT NULL, 
	PRIMARY KEY (book_id, genre_id), 
	FOREIGN KEY(book_id) REFERENCES book (id), 
	FOREIGN KEY(genre_id) REFERENCES category (id)
);
CREATE TABLE branch (
	id INTEGER NOT NULL, 
	name VARCHAR(150) NOT NULL, 
	name_key VARCHAR(300) NOT NULL, 
	address VARCHAR(250), 
	contacts VARCHAR(250), 
	PRIMARY KEY (id), 
	UNIQUE (name_key)
);
CREATE TABLE category (
	id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	parent_id INTEGER, 
	PRIMARY KEY (id), 
	FOREIGN KEY(parent_id) REFERENCES category (id)
);
CREATE TABLE cover (
	id INTEGER NOT NULL, 
	filename VARCHAR(255) NOT NULL, 
	mime_type VARCHAR(100) NOT NULL, 
	md5_hash VARCHAR(32) NOT NULL, 
	book_id INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (md5_hash), 
	UNIQUE (book_id), 
	FOREIGN KEY(book_id) REFERENCES book (id)
);
CREATE TABLE faculty (
	id INTEGER NOT NULL, 
	name VARCHAR(150) NOT NULL, 
	name_key VARCHAR(300) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name_key)
);
CREATE TABLE favorite (
	id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	book_id INTEGER NOT NULL, 
	added_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, book_id), 
	FOREIGN KEY(user_id) REFERENCES user (id), 
	FOREIGN KEY(book_id) REFERENCES book (id)
);
CREATE TABLE holding (
	id INTEGER NOT NULL, 
	book_id INTEGER NOT NULL, 
	branch_id INTEGER NOT NULL, 
	copies INTEGER NOT NULL CHECK (copies >= 0), 
	student_loans INTEGER NOT NULL CHECK (student_loans >= 0), 
	PRIMARY KEY (id), 
	UNIQUE (book_id, branch_id), 
	FOREIGN KEY(book_id) REFERENCES book (id), 
	FOREIGN KEY(branch_id) REFERENCES branch (id)
);
CREATE TABLE holding_faculty (
	holding_id INTEGER NOT NULL, 
	faculty_id INTEGER NOT NULL, 
	PRIMARY KEY (holding_id, faculty_id), 
	FOREIGN KEY(holding_id) REFERENCES holding (id) ON DELETE CASCADE, 
	FOREIGN KEY(faculty_id) REFERENCES faculty (id)
);
CREATE TABLE library_notice (
    id INTEGER NOT NULL PRIMARY KEY,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0)
);
CREATE TABLE review (
	id INTEGER NOT NULL, 
	book_id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	rating INTEGER NOT NULL, 
	text TEXT NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(book_id) REFERENCES book (id), 
	FOREIGN KEY(user_id) REFERENCES user (id)
);
CREATE TABLE user (
	id INTEGER NOT NULL, 
	username VARCHAR(80) NOT NULL, 
	email VARCHAR(120) NOT NULL, 
	password_hash VARCHAR(256) NOT NULL, 
	role VARCHAR(9), 
	is_verified BOOLEAN, 
	avatar_path VARCHAR(256), 
	PRIMARY KEY (id), 
	UNIQUE (username), 
	UNIQUE (email)
);
CREATE TABLE verification_request (
	id INTEGER NOT NULL, 
	user_id INTEGER NOT NULL, 
	message TEXT, 
	status VARCHAR(20), 
	reviewed_by INTEGER, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES user (id), 
	FOREIGN KEY(reviewed_by) REFERENCES user (id)
);
CREATE INDEX ix_holding_branch_id ON holding (branch_id);
CREATE INDEX ix_library_notice_title ON library_notice (title);
