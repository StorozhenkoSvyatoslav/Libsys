CREATE TABLE library_notice (
    id INTEGER NOT NULL PRIMARY KEY,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0)
);
