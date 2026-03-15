-- Update UNDERGROUND artists
UPDATE artists SET category = 'UNDERGROUND' WHERE LOWER(name) IN (
    'nettspend', 'untiljapan', 'tana', 'dom corleo', 'lil tracy',
    'rocco', 'zzz', 'destroy lonely', 'maxon margiela', 'apollo red',
    '5eb', 'freemyswag', 'raqbaby', 'xaviersobased', 'jordan adetunji',
    'drippinsopretty', 'sixzino', 'deathtoricky', 'slayr', 'hardrock',
    'yung bans', 'fakemink', 'lil rye', 'henny hermes',
    'lil pj', 'lil gotit'
);

-- Update RU artists
UPDATE artists SET category = 'RU' WHERE LOWER(name) IN (
    'bushido zho', 'soda luv', 'og buda', 'lovv66', 'voskresenskii',
    'baby melo', 'yasmi', 'doomee', 'джиган', '163onmyneck',
    'ак-47', 'триагрутрика', 'pastor napas', 'крип-а-крип', 'жак-энтони',
    'цинк уродов', 'magnum opus', 'орден', 'tveth', 'тима белорусских',
    'august', 'thomas mraz', 'молодой калуга', 'i61', 'fresco',
    'молодой платон', 'yungway', 'sapa13', 'czar', 'jone$ grifa',
    'saucebaby', 'eviljaneee', '5opka', 'code80', 'джон гарик'
);

-- Update MAJOR artists
UPDATE artists SET category = 'MAJOR' WHERE LOWER(name) IN (
    'swae lee', 'dc the don', 'french montana', 'young thug', 'skrilla',
    'lil tony', 'bossman dlow', 'polo g', 'trippie redd', 'sahbabii',
    'quando rondo', 'lil mosey', 'calboy', 'ebk jaaybo', 'kbjrrrr',
    'bleu', 'fredo bang', 'desiigner'
);

-- Show results
SELECT category, COUNT(*) as count FROM artists GROUP BY category ORDER BY category;