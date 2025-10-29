import os
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime

DATABASE_URL = os.getenv('DATABASE_URL')

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Watchlist(Base):
    __tablename__ = "watchlist"
    
    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    added_date = Column(DateTime, default=datetime.utcnow)
    notes = Column(String, nullable=True)

class PriceAlert(Base):
    __tablename__ = "price_alerts"
    
    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String, nullable=False, index=True)
    alert_type = Column(String, nullable=False)
    target_price = Column(Float, nullable=False)
    created_date = Column(DateTime, default=datetime.utcnow)
    triggered = Column(Boolean, default=False)
    triggered_date = Column(DateTime, nullable=True)
    active = Column(Boolean, default=True)

def init_db():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        return db
    finally:
        pass

def add_to_watchlist(symbol, name, notes=""):
    db = SessionLocal()
    try:
        existing = db.query(Watchlist).filter(Watchlist.symbol == symbol).first()
        if existing:
            return False, "Stock already in watchlist"
        
        watchlist_item = Watchlist(symbol=symbol, name=name, notes=notes)
        db.add(watchlist_item)
        db.commit()
        return True, "Stock added to watchlist"
    except Exception as e:
        db.rollback()
        return False, str(e)
    finally:
        db.close()

def remove_from_watchlist(symbol):
    db = SessionLocal()
    try:
        item = db.query(Watchlist).filter(Watchlist.symbol == symbol).first()
        if item:
            db.delete(item)
            db.commit()
            return True, "Stock removed from watchlist"
        return False, "Stock not found in watchlist"
    except Exception as e:
        db.rollback()
        return False, str(e)
    finally:
        db.close()

def get_watchlist():
    db = SessionLocal()
    try:
        items = db.query(Watchlist).order_by(Watchlist.added_date.desc()).all()
        return [{
            'id': item.id,
            'symbol': item.symbol,
            'name': item.name,
            'added_date': item.added_date,
            'notes': item.notes
        } for item in items]
    finally:
        db.close()

def add_price_alert(symbol, alert_type, target_price):
    db = SessionLocal()
    try:
        alert = PriceAlert(
            symbol=symbol,
            alert_type=alert_type,
            target_price=target_price
        )
        db.add(alert)
        db.commit()
        return True, "Alert created successfully"
    except Exception as e:
        db.rollback()
        return False, str(e)
    finally:
        db.close()

def get_active_alerts(symbol=None):
    db = SessionLocal()
    try:
        query = db.query(PriceAlert).filter(PriceAlert.active == True, PriceAlert.triggered == False)
        if symbol:
            query = query.filter(PriceAlert.symbol == symbol)
        alerts = query.order_by(PriceAlert.created_date.desc()).all()
        return [{
            'id': alert.id,
            'symbol': alert.symbol,
            'alert_type': alert.alert_type,
            'target_price': alert.target_price,
            'created_date': alert.created_date
        } for alert in alerts]
    finally:
        db.close()

def check_and_trigger_alerts(symbol, current_price):
    db = SessionLocal()
    triggered_alerts = []
    try:
        alerts = db.query(PriceAlert).filter(
            PriceAlert.symbol == symbol,
            PriceAlert.active == True,
            PriceAlert.triggered == False
        ).all()
        
        for alert in alerts:
            should_trigger = False
            if alert.alert_type == "Above" and current_price >= alert.target_price:
                should_trigger = True
            elif alert.alert_type == "Below" and current_price <= alert.target_price:
                should_trigger = True
            
            if should_trigger:
                alert.triggered = True
                alert.triggered_date = datetime.utcnow()
                triggered_alerts.append({
                    'symbol': alert.symbol,
                    'alert_type': alert.alert_type,
                    'target_price': alert.target_price,
                    'current_price': current_price
                })
        
        if triggered_alerts:
            db.commit()
    except Exception as e:
        db.rollback()
    finally:
        db.close()
    
    return triggered_alerts

def delete_alert(alert_id):
    db = SessionLocal()
    try:
        alert = db.query(PriceAlert).filter(PriceAlert.id == alert_id).first()
        if alert:
            db.delete(alert)
            db.commit()
            return True, "Alert deleted successfully"
        return False, "Alert not found"
    except Exception as e:
        db.rollback()
        return False, str(e)
    finally:
        db.close()
