from urllib.parse import urlencode, urlparse, parse_qs, urlunparse
from dotenv import load_dotenv
import os
from flask import current_app
 

CONS_DIR_ENV = r".env"
load_dotenv()
 
def get_db_path():
    dir_bd = os.getenv('DIR_BD')
    return dir_bd

def get_logger_path():
    dir_bd = os.getenv('LOG_FILE')
    return dir_bd
    

def validate_login_status(login_status): 
    return True

# delete & create new params when redirecting to new url
def update_params(url:str,old_params:str):
    
    
    # Parse url params to be passed when redirecting
    query_params = parse_qs(old_params[1:]) if old_params else {}
    
    if("alertas" in url):
        query_params["nombre"] = "ruben" 
    
    current_params = "?" + urlencode(query_params, doseq=True) 
    return current_params


def get_url_params(search):
    params = parse_qs(search.lstrip('?'))
    return params


def generate_url_params(params:dict):
    
    return "?" + urlencode(params)


def modify_href(original_href, new_pathname, new_params, drop = False):
    parsed_url = urlparse(original_href)

    query_params = parse_qs(parsed_url.query)
    
    if(drop == True):
        query_params = {}
    
    query_params.update(new_params)

    new_query = urlencode(query_params, doseq=True)

    new_url = urlunparse((
        parsed_url.scheme,
        parsed_url.netloc,
        new_pathname,  
        parsed_url.params,
        new_query,
        parsed_url.fragment
    ))
    current_app.logger.info("Nueva URL generada: %s", new_url)  # Log de la nueva URL generada

    return new_url

