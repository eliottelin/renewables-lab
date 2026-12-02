"""NOAA HRRR forecast point extraction with strict source-publication cutoffs."""
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
import json,time
from pathlib import Path
import numpy as np
import pandas as pd
import requests
from numcodecs import Blosc
from pyproj import CRS,Transformer
from src.caiso_pipeline import TZ,expected_index,sha256
from src.forecasting import issuance_and_cutoff

BASE='https://hrrrzarr.s3.amazonaws.com/'
POINTS={'Kern':(35.37,-119.02),'Mojave':(34.58,-118.12),'Imperial':(32.85,-115.57)}
FIELDS={'ghi':('surface','DSWRF','W m-2'),'temp':('2m_above_ground','TMP','K')}
RUN='m3_weather_v1'

class WeatherCache:
    def __init__(self,root,offline=False):
        self.root=Path(root)/'data/raw/weather/hrrr';self.offline=offline;self.session=requests.Session()
    def fetch(self,key):
        path=self.root/key;sidecar=path.with_name(path.name+'.meta.json')
        if path.exists() and sidecar.exists():
            body=path.read_bytes();meta=json.loads(sidecar.read_text())
            if sha256(body)!=meta['sha256'] or meta['url']!=BASE+key:raise ValueError('Weather cache checksum/URL mismatch')
            return body,meta
        if self.offline:raise FileNotFoundError(key)
        response=None
        for attempt in range(3):
            try:
                response=self.session.get(BASE+key,timeout=(10,45))
                if response.status_code in [429,500,502,503,504]:time.sleep(2**attempt);continue
                response.raise_for_status();break
            except requests.RequestException:
                if attempt==2:raise
                time.sleep(2**attempt)
        if response is None:raise RuntimeError('No NOAA response')
        response.raise_for_status();body=response.content
        if not body:raise ValueError('Empty weather object')
        meta={'url':BASE+key,'key':key,'sha256':sha256(body),'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),
              'source_last_modified':response.headers.get('Last-Modified'),'bytes':len(body)}
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(body);sidecar.write_text(json.dumps(meta,indent=2)+'\n')
        return body,meta


def published_before(metadata,issuance):
    raw=metadata.get('source_last_modified')
    if not raw:return False
    try:return pd.Timestamp(parsedate_to_datetime(raw)).tz_convert('UTC')<=pd.Timestamp(issuance).tz_convert('UTC')
    except (ValueError,TypeError):return False


def decode(body,metadata):
    if metadata['compressor']['id']!='blosc' or metadata.get('filters'):raise ValueError('Unexpected forecast encoding')
    dtype=np.dtype(metadata['dtype'])
    if dtype.kind!='f' or dtype.itemsize not in [2,4,8]:raise ValueError('Unexpected weather dtype')
    shape=tuple(metadata['chunks'])
    if np.prod(shape)>2_000_000:raise ValueError('Unexpected weather chunk size')
    result=np.frombuffer(Blosc().decode(body),dtype=dtype)
    if result.size!=np.prod(shape):raise ValueError('Weather chunk shape mismatch')
    result=result.reshape(shape).astype(float)
    fill=metadata.get('fill_value')
    if isinstance(fill,(int,float)):result[result==fill]=np.nan
    return result


def grid_points(cache):
    body,meta=cache.fetch('grid/HRRR_chunk_index.zarr/.zmetadata');description=json.loads(body)['metadata'];coords={};files=[meta]
    for dim in ['x','y']:
        raw,record=cache.fetch(f'grid/HRRR_chunk_index.zarr/{dim}/0');files.append(record)
        coords[dim]=decode(raw,description[f'{dim}/.zarray'])
    projection=CRS.from_proj4('+proj=lcc +lat_1=38.5 +lat_2=38.5 +lat_0=38.5 +lon_0=262.5 +R=6371229 +units=m +no_defs')
    transform=Transformer.from_crs('EPSG:4326',projection,always_xy=True);points={}
    for name,(lat,lon) in POINTS.items():
        x,y=transform.transform(lon,lat)
        ix=int(np.abs(coords['x']-x).argmin());iy=int(np.abs(coords['y']-y).argmin())
        points[name]={'y':iy,'x':ix,'chunk':f'0.{iy//150}.{ix//150}','local_y':iy%150,'local_x':ix%150,'latitude':lat,'longitude':lon}
    return points,files


def day_weather(root,day,points,offline=False):
    day=pd.Timestamp(day);issued,_=issuance_and_cutoff(day);run=(day-pd.DateOffset(days=1)).tz_localize('UTC')+pd.Timedelta(hours=12)
    start=day.strftime('%Y-%m-%d');end=(day+pd.DateOffset(days=1)).strftime('%Y-%m-%d')
    index=expected_index(start,end,'h');valid=index+pd.Timedelta(hours=1)
    output=pd.DataFrame(index=index);cache=WeatherCache(root,offline);records=[];errors=[]
    for field,(level,name,unit) in FIELDS.items():
        for point in points:output[f'{field}_{point}']=np.nan
        group=run.strftime(f'sfc/%Y%m%d/%Y%m%d_%Hz_fcst.zarr/{level}/{name}/')
        try:
            body,record=cache.fetch(group+'.zmetadata');records.append(record);metadata=json.loads(body)['metadata']
            array=metadata[f'{level}/{name}/.zarray'];attrs=metadata[f'{level}/{name}/.zattrs']
            if attrs['units']!=unit or array['shape']!=[48,1059,1799] or array['chunks']!=[48,150,150]:raise ValueError('Unexpected weather schema/units')
            raw,time_record=cache.fetch(group+'time/0');records.append(time_record)
            time_attrs=metadata['time/.zattrs']
            if time_attrs['units']!='hours since 1970-01-01':raise ValueError('Unexpected weather time units')
            times=pd.to_datetime(decode(raw,metadata['time/.zarray']).ravel(),unit='h',origin='unix',utc=True)
            if not times.equals(pd.date_range(run+pd.Timedelta(hours=1),periods=48,freq='h')):raise ValueError('Forecast run/valid-time mismatch')
            locations=times.get_indexer(valid)
            if (locations<0).any():raise ValueError('Forecast horizon does not cover delivery day')
            if not published_before(record,issued) or not published_before(time_record,issued):
                errors.append({'field':field,'reason':'metadata/time published after issuance or timestamp absent'});continue
            for chunk in sorted({item['chunk'] for item in points.values()}):
                raw,chunk_record=cache.fetch(group+f'{level}/{name}/'+chunk);records.append(chunk_record)
                if not published_before(chunk_record,issued):
                    errors.append({'field':field,'chunk':chunk,'reason':'chunk published after issuance or timestamp absent'});continue
                values=decode(raw,array)
                for point,location in points.items():
                    if location['chunk']!=chunk:continue
                    extracted=values[locations,location['local_y'],location['local_x']]
                    if field=='temp':extracted=extracted-273.15
                    if field=='ghi':extracted=np.where((extracted>=0)&(extracted<=1500),extracted,np.nan)
                    else:extracted=np.where((extracted>=-60)&(extracted<=65),extracted,np.nan)
                    output[f'{field}_{point}']=extracted
        except (requests.RequestException,ValueError,KeyError,FileNotFoundError,RuntimeError) as exc:
            errors.append({'field':field,'reason':str(exc)})
    output['weather_available']=output.notna().all(axis=1).astype(float)
    output['delivery_date']=start;output['forecast_run_utc']=run.isoformat();output['issued_at']=issued.isoformat()
    return output,{'delivery_date':start,'run_utc':run.isoformat(),'issued_at':issued.isoformat(),'available_hours':int(output.weather_available.sum()),'expected_hours':len(index),'errors':errors,'files':records}


def acquire(root,start,end,offline=False):
    root=Path(root);folder=root/'data/processed'/RUN;folder.mkdir(parents=True,exist_ok=True)
    points,grid_files=grid_points(WeatherCache(root,offline));days=pd.date_range(start,end,inclusive='left');frames=[];records=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(day_weather,root,day,points,offline):day for day in days}
        for number,future in enumerate(as_completed(futures),1):
            frame,record=future.result();frames.append(frame);records.append(record)
            if number%25==0 or number==len(days):print(f'Weather days: {number}/{len(days)}',flush=True)
    frame=pd.concat(frames).sort_index();name=f'weather_{start}_{end}'
    frame.to_parquet(folder/f'{name}.parquet')
    identity={'source':'NOAA HRRR Zarr forecast 12 UTC D-1; source object timestamp <= issuance','points':points,'start':start,'end':end,
              'code_sha256':sha256(Path(__file__).read_bytes()),'grid_files':grid_files,'days':sorted(records,key=lambda r:r['delivery_date']),
              'parquet_sha256':sha256((folder/f'{name}.parquet').read_bytes())}
    identity['dataset_id']=sha256(json.dumps(identity,sort_keys=True).encode())[:16]
    (folder/f'{name}.json').write_text(json.dumps(identity,indent=2)+'\n')
    print('Weather dataset',identity['dataset_id'],'available hours',int(frame.weather_available.sum()),'/',len(frame),flush=True)
    return identity
