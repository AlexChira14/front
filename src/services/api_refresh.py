import requests
import logging
from typing import Optional, Dict, Any
import os
from flask import current_app
from src.extensions import db
from sqlalchemy import text
import time
from urllib.parse import urljoin
 
class APIRefresh:
    def __init__(self, base_url: str=None):
        base = base_url or os.getenv('BACKEND_API_URL', 'http://127.0.0.1:5000')
        self.base_url=base if base.endswith('/') else f"{base}/"
        self.timeout = 10000
 
    def health_check(self) -> Dict[str, Any]:
        """Verifica si el backend está disponible"""
        try:
            url = self.base_url
            current_app.logger.info(f"Health check URL: {url}")
            current_app.logger.info(f"Health check URL: {url}")
            response = requests.get(
                url,
                timeout=5
            )
           
            response.raise_for_status()
            result = response.json()
           
            current_app.logger.info(f"Health check exitoso: {result}")
            current_app.logger.info(f"Health check exitoso: {result}")
            return result
           
        except requests.exceptions.ConnectionError as e:
            current_app.logger.error(f"Error de conexión en health check: {e}")
            current_app.logger.error(f"URL intentada: {url}") 
            raise
        except requests.exceptions.Timeout:
            current_app.logger.error(f"Timeout en health check después de 5s") 
            raise
        except Exception as e:
            current_app.logger.error(f"Error en health check: {e}") 
            raise
 
    def refresh(self) -> Dict[str, Any]:    
       
        try:
            current_app.logger.info("Llamando al Procedimiento Almacenado")
            start_time = time.time() 
            
            current_app.logger.info('INICIANDO CONSULTA DE VISTAS MATERIALIZADAS') 
            self._query_materialized_views() 
            current_app.logger.info('CONSULTA DE VISTAS COMPLETADA') 
 
            return {"success": True, "result": "PRUEBA: CAMBIAR A result"}      
       
        except requests.exceptions.Timeout:
            current_app.logger.error("Timeout en la solicitud")
            current_app.logger.info('TIMEOUT: El proceso excedió el tiempo límite')
            return {"success": False, "error": "Timeout: El proceso tardó más de lo esperado"}
           
        except requests.exceptions.RequestException as e:
            current_app.logger.error(f"Error al refrescar los informes: {str(e)}") 
            return {"success": False, "error": str(e)}
           
        except Exception as e:
            current_app.logger.error(f"Error inesperado: {str(e)}") 
            return {"success": False, "error": f"Error inesperado: {str(e)}"}          
               
    def _query_materialized_views(self):
        """Consultar vistas materializadas con conexiones completamente independientes"""
        VISTAS = [
            'valoracion_garantias', 'balance_date', 'balance_date_ge',
            'vba101_cn_pp_aux', 'vba101_cn_pp_avs', 'vba102_cn_cv_aux',
            'vba102_cn_cv', 'vba201_cncl_pp', 'vba202_cncl_cv',
            'vba301_cl', 'vba401_smf', 'vbb101_pp_gr', 'vba101_cn_pp',
            'vbc000_prmtr_cn_pp', 'vbc000_prmtr_cn_cv', 'vbc000_prmtr_cl',
            'vbc101_cn_pp', 'vbc101_cn_pp_clmn', 'vbc101_cn_pp_avs',
            'vbc102_cn_cv', 'vbc103_cn_cancel_todate', 'vbc201_cncl_pp',
            'vbc202_cncl_cv', 'vbc301_cl', 'vbc401_smf', 'vbg101_pp',
            'vbi101_cirbe_ht', 'vbi101_cirbe_ht_ee', 'vbi101_cirbe_ht_mrc',
            'vbi101_cirbe', 'vbi102_cirbe_mnl01', 'vbi102_cirbe_mnl02',
            'vbi102_cirbe_mnl03', 'vbi102_cirbe_mnl', 'vbi103_cirbe_bde',
            'vbi103_cirbe_bde_prmtr', 'vbi105_cirbe_rpt_pp_gr', 'vbi105_cirbe_rpt_base',
            'vbi105_cirbe_rpt', 'vbi111_prms_cv', 'vbi112_prms_pp',
            'vbi121_outsgr_cn', 'vbi122_outsgr_cncl', 'vbi123_outsgr_gr',
            'vbi131_cn_gr_cv_dtl', 'vbi131_cn_gr_cv_agg', 'vbi131_cn_gr_cv',
            'vbi141_cob_rsm', 'vbi142_cob', 'vwa', 'vwz',
            'vhc101_ms_pesos', 'vhc102_ms_atributos', 'vhc103_ms_lookthrough',
            'vhc201_sb_garantias', 'vhc202_sb_lookthrough', 'zzz_renta_fija',
            'vhc203_sb_lookthrough_haircuts_criteria', 'vhc203_sb_lookthrough_haircuts',
            'vhc300_sb_contratos_garantias_lookthough_haircut_aux',
            'vhc300_sb_contratos_garantias_lookthough_haircut',
            'vhc301_sb_contratos', 'vhc301_sb_garantias',
            'vhc301_sb_garantias_con_lookthrough', 'vhc302_estadísticas',
            'contratos_nuevos', 'garantias_excedidas',
            'cuenta_valores_modificada', 'cambio_id', 'valoracion_garantias_his',
            'vba101_cn_pp_aux_his',  'vba102_cn_cv_his', 'vba101_cn_pp_his',
            'vba101_cn_pp_cancel_his','vbb101_pp_gr_his', 'vbc101_cn_pp_his',
            'vbc101_cn_pp_cancel_his', 'vbc102_cn_cv_his'
        ]
       
        current_app.logger.info(f'\nConsultando {len(VISTAS)} vistas materializadas...') 
       
        successful_queries = 0
        failed_queries = 0
        empty_views = 0
        not_populated_views = 0
       
        for i, vista in enumerate(VISTAS, 1):
            current_app.logger.info(f"\n[{i:2d}/{len(VISTAS)}] VISTA: {vista}")
           
            # CONEXIÓN COMPLETAMENTE NUEVA PARA CADA VISTA
            connection = None
            transaction = None  
           
            try:
                # Crear nueva conexión para cada vista
                connection = db.engine.connect()
                transaction = connection.begin()  
               
                current_app.logger.info(f"Refrescando vista materializada '{vista}'...")
                import time
                start_time = time.time()
               
                connection.execute(text(f"""REFRESH MATERIALIZED VIEW public.{vista} WITH DATA"""))
               
                elapsed_time = time.time() - start_time
                current_app.logger.info(f"Refresh completado en {elapsed_time:.2f} segundos")
               
                transaction.commit()  
                # Verificar si es vista materializada y si está poblada
                check_materialized = text("""
                    SELECT
                        schemaname,
                        matviewname,
                        ispopulated
                    FROM pg_matviews
                    WHERE schemaname = 'public'
                    AND matviewname = :vista_name
                    UNION ALL
                    SELECT
                        schemaname,
                        tablename as matviewname,
                        true as ispopulated
                    FROM pg_tables
                    WHERE schemaname = 'public'
                    AND tablename = :vista_name
                    UNION ALL
                    SELECT
                        schemaname,
                        viewname as matviewname,
                        true as ispopulated
                    FROM pg_views
                    WHERE schemaname = 'public'
                    AND viewname = :vista_name;
                """)
               
                check_result = connection.execute(check_materialized, {"vista_name": vista})
                view_info = check_result.fetchone()
               
                if not view_info:
                    current_app.logger.info(f"La vista/tabla '{vista}' no existe")
                    failed_queries += 1
                    continue
               
                # Verificar si está poblada (solo para vistas materializadas)
                if not view_info[2]:  # ispopulated = False
                    current_app.logger.info(f"Vista materializada '{vista}' existe pero NO está poblada")
                    current_app.logger.info(f"Sugerencia: Ejecutar REFRESH MATERIALIZED VIEW {vista};")
                    not_populated_views += 1
                    failed_queries += 1
                    continue
               
                current_app.logger.info(f"Vista encontrada y poblada")
               
                # Obtener información básica de la vista
                count_query = text(f"SELECT COUNT(*) as total FROM public.{vista}")
                count_result = connection.execute(count_query)
                total_rows = count_result.scalar()
               
                if total_rows == 0:
                    current_app.logger.info(f"Vista vacía (0 registros)")
                    empty_views += 1
                    successful_queries += 1
                    continue
               
                # Consultar muestra de datos
                sample_query = text(f"SELECT * FROM public.{vista} LIMIT 5")
                sample_result = connection.execute(sample_query)
                sample_rows = sample_result.fetchall()
                columns = sample_result.keys()
               
                # Mostrar muestra de datos
                for j, row in enumerate(sample_rows, 1):
                    row_dict = dict(zip(columns, row))
                    limited_dict = {k: v for k, v in list(row_dict.items())[:3]}
               
                successful_queries += 1
                current_app.logger.info(f"Consulta exitosa")
               
            except Exception as e:
                error_msg = str(e)
                current_app.logger.error(f"Error: {error_msg}")
               
                # Clasificar tipos de errores
                if "has not been populated" in error_msg:
                    current_app.logger.info(f"Solución: REFRESH MATERIALIZED VIEW public.{vista};")
                    not_populated_views += 1
                elif "does not exist" in error_msg:
                    current_app.logger.info(f"La vista '{vista}' no existe en el esquema public")
                elif "InFailedSqlTransaction" in error_msg:
                    current_app.logger.info(f"Transacción fallida - usando nueva conexión para siguientes vistas")
               
                failed_queries += 1
                current_app.logger.error(f"Error consultando vista {vista}: {error_msg}")
               
            finally: 
                if connection:
                    try:
                        connection.close()
                    except:
                        pass
       
        # Resumen final detallado
        current_app.logger.info(f"RESUMEN DETALLADO DE CONSULTAS:")
        current_app.logger.info(f"Exitosas: {successful_queries}")
        current_app.logger.info(f"Fallidas: {failed_queries}")
        current_app.logger.info(f"Vacías: {empty_views}")
        current_app.logger.info(f"No pobladas: {not_populated_views}")
        current_app.logger.info(f"Tasa de éxito: {(successful_queries/(successful_queries+failed_queries)*100):.1f}%")
       
        if not_populated_views > 0:
            current_app.logger.info(f"\n VISTAS MATERIALIZADAS SIN POBLAR:")
            current_app.logger.info(f"   Ejecuta los siguientes comandos para poblarlas:")
            current_app.logger.info(f"   (Esto puede tardar varios minutos)") 
       
    def _handle_error_response(self, response) -> str:
        try:
            error_data = response.json()
            error_msg = error_data.get('details', error_data.get('error', 'Error desconocido'))
            current_app.logger.info(f"Error 500 - {error_msg}")
            return error_msg
        except:
            error_msg = response.text
            current_app.logger.error(f"Error 500 - {error_msg}")
            return error_msg
       
api_refresh = APIRefresh()