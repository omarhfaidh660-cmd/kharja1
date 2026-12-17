create temp table st(osm_id text, cat text, name text, city text, lat double precision, lng double precision, phone text, website text, hours text);
\copy st from 'osm.csv' with (format csv, header true)

insert into places(name,category_id,city,lat,lng,phone,website,hours,status,verified,source,osm_id)
select left(s.name,120), c.id, nullif(s.city,''), s.lat, s.lng, nullif(s.phone,''), nullif(s.website,''), nullif(s.hours,''),
       :'pstatus', false, 'osm', s.osm_id
from st s join place_categories c on c.slug=s.cat
on conflict (osm_id) do nothing;

select c.slug, count(*) as osm_places
from places p join place_categories c on c.id=p.category_id
where p.source='osm' group by c.slug order by 2 desc;
